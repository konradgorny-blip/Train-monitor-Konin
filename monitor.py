"""
Pociągi przez Konin – monitor opóźnień dla GitHub Actions.
Logika jak w IC3823_opoznienie.py (bez powiadomień Windows).
Wynik zapisuje do pliku JSON czytanego przez stronę.

Użycie: python monitor.py WYJSCIE.json [--force]
  --force  pomija sprawdzanie okna czasowego (do testów)
Kod wyjścia: 0 = zapisano status, 3 = poza oknem (nic nie zapisano).
"""

import json, re, sys, time
from datetime import datetime, time as dtime
from zoneinfo import ZoneInfo

import requests
from bs4 import BeautifulSoup

# Kolejność zgodna z rozkładem przyjazdów do Konina.
# Przy korekcie rozkładu PKP zmieniaj numery tylko tutaj.
POCIAGI = ["145", "1612", "3822", "42"]

STREFA = ZoneInfo("Europe/Warsaw")
# Okno automatycznego sprawdzania (codziennie). Sprawdzenie z aplikacji działa zawsze (--force).
OKNO_OD, OKNO_DO = dtime(13, 0), dtime(16, 30)

STACJA_KONIN = "5100026"
GODZINY_LIST = ["06:00", "14:00"]


def w_oknie(teraz):
    return OKNO_OD <= teraz.time() <= OKNO_DO


def numer_pasuje(numer, tekst):
    # Dokładne dopasowanie numeru, żeby "42" nie trafiło w "8420"
    return re.search(rf"(?<!\d){numer}(?!\d)", tekst) is not None


# Ponawianie: rozklad-pkp.pl bywa niedostępny z serwerów GitHuba (zrywa połączenie).
PRZERWY_PONOWIEN = [5, 10, 20]            # sekundy między kolejnymi próbami
TIMEOUT = (10, 25)                        # (połączenie, odczyt) w sekundach


def pobierz(s, url, opis):
    """GET z ponawianiem. Zwraca odpowiedź albo None po wyczerpaniu prób."""
    for proba in range(len(PRZERWY_PONOWIEN) + 1):
        try:
            r = s.get(url, timeout=TIMEOUT)
            r.raise_for_status()
            if proba:
                print(f"{opis}: udało się za {proba + 1}. razem")
            return r
        except Exception as e:
            print(f"{opis}: próba {proba + 1} nieudana: {type(e).__name__}")
            if proba < len(PRZERWY_PONOWIEN):
                time.sleep(PRZERWY_PONOWIEN[proba])
    return None


def pobierz_linki(s, dzisiaj):
    """Zwraca (linki, czy_jakakolwiek_lista_pobrana)."""
    linki = {}
    pobrano = False
    for godzina in GODZINY_LIST:
        url_lista = (
            "https://rozklad-pkp.pl/pl/sq"
            f"?input={STACJA_KONIN}&boardType=dep&date={dzisiaj}"
            f"&time={godzina}&maxJourneys=50&start=yes"
        )
        r = pobierz(s, url_lista, f"Lista od {godzina}")
        if r is None:
            continue
        pobrano = True

        soup = BeautifulSoup(r.text, "html.parser")
        for a in soup.find_all("a", href=True):
            if "ti?" not in a["href"]:
                continue
            tekst_a = a.get_text(" ", strip=True)
            for numer in POCIAGI:
                if numer not in linki and numer_pasuje(numer, tekst_a):
                    href = a["href"]
                    linki[numer] = href if href.startswith("http") else "https://rozklad-pkp.pl" + href
        time.sleep(1)
    return linki, pobrano


def odczytaj_przebieg(s, numer, link):
    """Zwraca (akt, konin, stacja, godzina_konin). akt=None oznacza brak danych."""
    r = pobierz(s, link, f"Przebieg {numer}")
    if r is None:
        return None, None, None, None

    soup = BeautifulSoup(r.text, "html.parser")
    caly_tekst = soup.get_text()

    akt = stacja = konin = godzina_konin = None

    for tr in soup.find_all("tr"):
        tekst = tr.get_text(" ", strip=True)
        tekst = re.sub(r"zwiń\s*rozwiń\s*", "", tekst, flags=re.I).strip()
        tekst = re.sub(r"\s+", " ", tekst)
        if len(tekst) < 3:
            continue

        # Nazwa stacji = tekst przed pierwszą godziną albo przed "ok." (stacje bez postoju)
        m_stacja = re.match(r"^([A-ZŁŚŻŹĆŃ][^\d]+?)\s+(?:\d{1,2}:\d{2}|ok\.)", tekst)
        nazwa = m_stacja.group(1).strip() if m_stacja else ""
        to_konin = "konin" in nazwa.lower()

        # Godzina rozkładowa w Koninie: druga godzina (odjazd), a gdy jest jedna – ta jedna
        if to_konin:
            godziny = re.findall(r"\d{1,2}:\d{2}", tekst)
            if godziny:
                godzina_konin = godziny[1] if len(godziny) > 1 else godziny[0]

        m_opozn = re.search(r"ok\.\s*\+\s*(\d+)\s*min", tekst, re.I)
        if m_opozn:
            minuty = int(m_opozn.group(1))
            if akt is None:
                akt, stacja = minuty, nazwa
            if to_konin:
                konin = minuty
        elif to_konin and re.search(r"\d{1,2}:\d{2}", tekst):
            konin = 0

    if godzina_konin and len(godzina_konin) == 4:
        godzina_konin = "0" + godzina_konin

    if akt is None:
        # Brak "ok. +X min." w całym przebiegu = punktualnie (o ile to ten pociąg)
        if numer_pasuje(numer, caly_tekst):
            return 0, 0, None, godzina_konin
        return None, None, None, godzina_konin

    if konin is None:
        konin = akt
    return akt, konin, stacja, godzina_konin


def pobierz_opoznienie(s, numer, link):
    wynik = odczytaj_przebieg(s, numer, link)
    if wynik[0] == 0:
        # Strona potrafi chwilowo zwrócić przebieg bez opóźnień – sprawdź drugi raz
        time.sleep(3)
        drugi = odczytaj_przebieg(s, numer, link)
        if drugi[0]:
            print(f"{numer}: drugi odczyt pokazał opóźnienie")
            return drugi
    return wynik


def main():
    if len(sys.argv) < 2:
        print(__doc__)
        sys.exit(2)
    wyjscie = sys.argv[1]
    force = "--force" in sys.argv[2:]

    teraz = datetime.now(STREFA)
    if not force and not w_oknie(teraz):
        print(f"Poza oknem pracy ({teraz:%a %H:%M} Europe/Warsaw) – kończę.")
        sys.exit(3)

    s = requests.Session()
    s.headers.update({
        "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
                      "(KHTML, like Gecko) Chrome/148.0.0.0 Safari/537.36",
        "Accept": "text/html,application/xhtml+xml,*/*;q=0.8",
        "Accept-Language": "pl-PL,pl;q=0.9",
    })

    linki, pobrano = pobierz_linki(s, teraz.strftime("%d.%m.%y"))

    pociagi = []
    for numer in POCIAGI:
        link = linki.get(numer)
        if not link:
            print(f"Nie znaleziono pociągu {numer}")
            pociagi.append({"numer": numer, "godzina": None, "akt": None, "konin": None, "stacja": None})
            continue
        akt, konin, stacja, godzina = pobierz_opoznienie(s, numer, link)
        print(f"{numer}: godz={godzina} akt={akt} stacja={stacja} konin={konin}")
        pociagi.append({"numer": numer, "godzina": godzina, "akt": akt, "konin": konin, "stacja": stacja})
        time.sleep(1)

    status = {
        "wygenerowano": datetime.now(STREFA).isoformat(timespec="seconds"),
        "data": teraz.strftime("%Y-%m-%d"),
        "pociagi": pociagi,
    }
    if not pobrano:
        status["blad"] = "rozklad-pkp.pl nie odpowiedział serwerowi GitHuba"
    with open(wyjscie, "w", encoding="utf-8") as f:
        json.dump(status, f, ensure_ascii=False, indent=2)
    print(json.dumps(status, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
