"""
Pociągi przez Konin – monitor opóźnień (uruchamiany przez GitHub Actions na komputerze z runnerem).
Logika jak w IC3823_opoznienie.py (bez powiadomień Windows).
Wynik zapisuje do pliku JSON czytanego przez stronę.

Użycie: python monitor.py WYJSCIE.json [--force] [--data DD.MM.RRRR]
  --force  pomija sprawdzanie okna czasowego
  --data   sprawdza inny dzień (do testów, np. rozkładu po zmianie)
Kod wyjścia: 0 = zapisano status, 3 = poza oknem (nic nie zapisano).
"""

import json, re, sys, time
from datetime import date, datetime, time as dtime, timedelta
from zoneinfo import ZoneInfo

import requests
from bs4 import BeautifulSoup

STREFA = ZoneInfo("Europe/Warsaw")
STACJA_KONIN = "5100026"

# ------------------------------------------------------------------
# Rozkłady jazdy. Obowiązuje ostatni wpis, którego "od" <= dzisiaj.
# Przy kolejnej korekcie rozkładu PKP dopisz tu nowy wpis.
#   pociagi – numery w kolejności odjazdu z Konina
#   listy   – od których godzin pobierać tablicę odjazdów z Konina (każda ma ~50 kursów)
#   okno    – godziny automatycznego sprawdzania (Europe/Warsaw); „Sprawdź teraz” działa zawsze
# ------------------------------------------------------------------
ROZKLADY = [
    {
        "od": date(2000, 1, 1),
        "pociagi": ["145", "1612", "3822", "42"],
        "listy": ["06:00", "14:00"],
        "okno": (dtime(12, 0), dtime(16, 30)),
    },
    {
        # Rozkład PKP od 13.12.2026, kierunek Poznań
        "od": date(2026, 12, 13),
        "pociagi": ["38122", "79397", "44", "145", "17307", "42",
                    "79381", "28104", "79383", "17309", "38124", "40"],
        "listy": ["14:00", "15:30", "17:00"],
        "okno": (dtime(14, 0), dtime(19, 0)),
    },
]

STACJA_KONIN_NAZWA = "konin"            # dokładnie „Konin”, nie „Konin Zachód”
STACJA_POZNAN_NAZWA = "poznań główny"   # dokładnie „Poznań Główny”, nie „Poznań Wschód”/„Garbary”

# Drugi odczyt „punktualnego” przebiegu tylko dla pociągów odjeżdżających z Konina
# od 120 min temu do 180 min naprzód (oszczędza zapytania do rozklad-pkp.pl)
DRUGI_ODCZYT_OD_MIN, DRUGI_ODCZYT_DO_MIN = -120, 180


def rozklad_na(dzien):
    return [r for r in ROZKLADY if r["od"] <= dzien][-1]


def numer_pasuje(numer, tekst):
    # Dokładne dopasowanie numeru, żeby "42" nie trafiło w "8420", a "40" w "17140"
    return re.search(rf"(?<!\d){numer}(?!\d)", tekst) is not None


def norm_godz(g):
    return ("0" + g) if g and len(g) == 4 else g


# Ponawianie: połączenie z rozklad-pkp.pl bywa zrywane.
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


def pobierz_linki(s, dzien_txt, rozklad):
    """Zwraca ({numer: {link, kategoria, odjazd}}, czy_jakakolwiek_lista_pobrana)."""
    znalezione = {}
    pobrano = False
    for godzina in rozklad["listy"]:
        if len(znalezione) == len(rozklad["pociagi"]):
            break  # wszystkie już są – kolejna lista niepotrzebna
        url_lista = (
            "https://rozklad-pkp.pl/pl/sq"
            f"?input={STACJA_KONIN}&boardType=dep&date={dzien_txt}"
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
            tekst_a = a.get_text(" ", strip=True)          # np. "KW 79397 ZOBACZ PEŁNĄ TRASĘ"
            for numer in rozklad["pociagi"]:
                if numer in znalezione or not numer_pasuje(numer, tekst_a):
                    continue
                m_kat = re.match(r"([A-ZĄĆĘŁŃÓŚŹŻ]{1,5})\s+\d", tekst_a)
                tr = a.find_parent("tr")
                tekst_tr = tr.get_text(" ", strip=True) if tr else ""
                m_godz = re.search(r"\b(\d{1,2}:\d{2})\b", tekst_tr)
                # Prognoza odjazdu z Konina z tablicy: "16:42 ok. +20 min. ok. +20 min. EIC 42 ..."
                # (szukamy tylko przed nazwą pociągu, żeby nie złapać nic z dalszej części wiersza)
                przed = tekst_tr.split(tekst_a.split(" ZOBACZ")[0])[0]
                m_tab = re.search(r"ok\.\s*\+\s*(\d+)\s*min", przed, re.I)
                href = a["href"]
                # Bez daty strona przebiegu nie ma danych bieżących (opóźnień) – dopisujemy ją
                href = href.rstrip("&") + f"&date={dzien_txt}"
                znalezione[numer] = {
                    "link": href if href.startswith("http") else "https://rozklad-pkp.pl" + href,
                    "kategoria": m_kat.group(1) if m_kat else None,
                    "odjazd": norm_godz(m_godz.group(1)) if m_godz else None,
                    "tablica": int(m_tab.group(1)) if m_tab else None,
                }
        time.sleep(1)
    return znalezione, pobrano


def odczytaj_przebieg(s, numer, link):
    """Zwraca dict: akt, konin, stacja, godzina (odjazd z Konina), poznan (przyjazd do Poznania Gł.).
    akt=None oznacza brak danych."""
    wynik = {"akt": None, "konin": None, "stacja": None, "godzina": None, "poznan": None}
    r = pobierz(s, link, f"Przebieg {numer}")
    if r is None:
        return wynik

    soup = BeautifulSoup(r.text, "html.parser")
    caly_tekst = soup.get_text()
    akt = stacja = konin = None
    # Stacje już minięte nie mają "ok. +X min." – prognoza zaczyna się od następnej stacji.
    # Bieżące miejsce = ostatnia stacja przed pierwszym wierszem z opóźnieniem.
    ostatnia_minieta = None

    for tr in soup.find_all("tr"):
        tekst = tr.get_text(" ", strip=True)
        tekst = re.sub(r"zwiń\s*rozwiń\s*", "", tekst, flags=re.I).strip()
        tekst = re.sub(r"\s+", " ", tekst)
        if len(tekst) < 3:
            continue

        # Nazwa stacji = tekst przed pierwszą godziną albo przed "ok." (stacje bez postoju)
        m_stacja = re.match(r"^([A-ZŁŚŻŹĆŃ][^\d]+?)\s+(?:\d{1,2}:\d{2}|ok\.)", tekst)
        nazwa = m_stacja.group(1).strip() if m_stacja else ""
        to_konin = nazwa.lower() == STACJA_KONIN_NAZWA
        godziny = re.findall(r"\d{1,2}:\d{2}", tekst)

        # Godzina rozkładowa w Koninie: druga godzina (odjazd), a gdy jest jedna – ta jedna
        if to_konin and godziny:
            wynik["godzina"] = norm_godz(godziny[1] if len(godziny) > 1 else godziny[0])
        # Przyjazd do Poznania Głównego: pierwsza godzina w wierszu
        if nazwa.lower() == STACJA_POZNAN_NAZWA and godziny:
            wynik["poznan"] = norm_godz(godziny[0])

        m_opozn = re.search(r"ok\.\s*\+\s*(\d+)\s*min", tekst, re.I)
        if m_opozn:
            minuty = int(m_opozn.group(1))
            if akt is None:
                # gdy opóźniona jest już stacja początkowa (pociąg nie ruszył) – ta stacja
                akt, stacja = minuty, ostatnia_minieta or nazwa
            if to_konin:
                konin = minuty
        else:
            if akt is None and nazwa:
                ostatnia_minieta = nazwa
            if to_konin and godziny:
                konin = 0

    if akt is None:
        # Brak "ok. +X min." w całym przebiegu = punktualnie (o ile to ten pociąg)
        if numer_pasuje(numer, caly_tekst):
            wynik.update(akt=0, konin=0)
        return wynik

    wynik.update(akt=akt, stacja=stacja, konin=konin if konin is not None else akt)
    return wynik


def pobierz_opoznienie(s, numer, link, drugi_odczyt):
    wynik = odczytaj_przebieg(s, numer, link)
    if wynik["akt"] == 0 and drugi_odczyt:
        # Strona potrafi chwilowo zwrócić przebieg bez opóźnień – sprawdź drugi raz
        time.sleep(3)
        drugi = odczytaj_przebieg(s, numer, link)
        if drugi["akt"]:
            print(f"{numer}: drugi odczyt pokazał opóźnienie")
            return drugi
    return wynik


def main():
    argumenty = sys.argv[1:]
    if not argumenty:
        print(__doc__)
        sys.exit(2)
    wyjscie = argumenty[0]
    force = "--force" in argumenty

    teraz = datetime.now(STREFA)
    dzien = teraz.date()
    if "--data" in argumenty:
        dzien = datetime.strptime(argumenty[argumenty.index("--data") + 1], "%d.%m.%Y").date()
    rozklad = rozklad_na(dzien)

    od, do = rozklad["okno"]
    if not force and not (od <= teraz.time() <= do):
        print(f"Poza oknem pracy {od:%H:%M}–{do:%H:%M} ({teraz:%H:%M} Europe/Warsaw) – kończę.")
        sys.exit(3)

    s = requests.Session()
    s.headers.update({
        "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
                      "(KHTML, like Gecko) Chrome/148.0.0.0 Safari/537.36",
        "Accept": "text/html,application/xhtml+xml,*/*;q=0.8",
        "Accept-Language": "pl-PL,pl;q=0.9",
    })

    znalezione, pobrano = pobierz_linki(s, dzien.strftime("%d.%m.%y"), rozklad)

    def minuty_do_odjazdu(godz):
        if not godz:
            return None
        hh, mm = map(int, godz.split(":"))
        odjazd = datetime.combine(dzien, dtime(hh, mm), tzinfo=STREFA)
        return (odjazd - teraz) / timedelta(minutes=1)

    pociagi = []
    for numer in rozklad["pociagi"]:
        info = znalezione.get(numer)
        wpis = {"numer": numer, "kategoria": None, "godzina": None, "poznan": None,
                "akt": None, "konin": None, "stacja": None}
        if not info:
            print(f"Nie znaleziono pociągu {numer}")
            pociagi.append(wpis)
            continue
        wpis.update(kategoria=info["kategoria"], godzina=info["odjazd"])

        do_odjazdu = minuty_do_odjazdu(info["odjazd"])
        drugi = do_odjazdu is None or DRUGI_ODCZYT_OD_MIN <= do_odjazdu <= DRUGI_ODCZYT_DO_MIN
        p = pobierz_opoznienie(s, numer, info["link"], drugi)
        wpis.update(akt=p["akt"], konin=p["konin"], stacja=p["stacja"], poznan=p["poznan"],
                    godzina=p["godzina"] or info["odjazd"])
        # Strona przebiegu bywa bez danych o opóźnieniu, a tablica odjazdów z Konina je ma.
        # Prognoza z tablicy to wprost opóźnienie odjazdu z Konina – ma pierwszeństwo.
        tab = info.get("tablica")
        if tab:
            wpis["konin"] = tab
            if not wpis["akt"]:
                wpis.update(akt=tab, stacja=None)   # aktualnej stacji nie znamy
            print(f"{numer}: tablica w Koninie: +{tab} min")
        print(f"{numer} {wpis['kategoria']}: {wpis['godzina']}→{wpis['poznan']} "
              f"akt={wpis['akt']} stacja={wpis['stacja']} konin={wpis['konin']}")
        pociagi.append(wpis)
        time.sleep(1)

    status = {
        "wygenerowano": datetime.now(STREFA).isoformat(timespec="seconds"),
        "data": dzien.strftime("%Y-%m-%d"),
        "pociagi": pociagi,
    }
    if not pobrano:
        status["blad"] = "rozklad-pkp.pl nie odpowiedział"
    with open(wyjscie, "w", encoding="utf-8") as f:
        json.dump(status, f, ensure_ascii=False, indent=2)
    print(json.dumps(status, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
