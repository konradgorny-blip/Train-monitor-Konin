# Pociągi przez Konin

Monitor opóźnień pociągów przez Konin jako aplikacja na telefon (PWA na GitHub Pages).

Strona: https://konradgorny-blip.github.io/Train-monitor-Konin/

## Jak to działa
- `.github/workflows/monitor.yml` uruchamia się pn–czw co 5 minut (cron 11:00–15:55 UTC).
  `monitor.py` sprawdza godzinę w Europe/Warsaw i pobiera dane tylko w oknie 13:00–16:30.
- `monitor.py` czyta listę odjazdów z Konina na rozklad-pkp.pl, przebiegi czterech pociągów
  i zapisuje `status.json`, publikowany razem ze stroną z folderu `site/`.
- Strona (`site/index.html`) odświeża `status.json` co minutę i sama wylicza, czy pociąg już odjechał.

## Zmiana numerów pociągów
Edytuj listę `POCIAGI` na początku `monitor.py` (kolejność = kolejność przyjazdów do Konina).

## Ręczne uruchomienie
Actions → Monitor pociągów → Run workflow. Zaznacz „Pobierz dane także poza oknem”, żeby pobrać dane o dowolnej porze.
