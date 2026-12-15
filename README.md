# Pociągi przez Konin

Monitor opóźnień pociągów przez Konin jako aplikacja na telefon (PWA na GitHub Pages).

Strona: https://konradgorny-blip.github.io/Train-monitor-Konin/

## Jak to działa
- Przycisk „Sprawdź teraz” w aplikacji uruchamia `.github/workflows/monitor.yml` przez API GitHuba
  (token fine-grained z uprawnieniem Actions: Read and write tylko do tego repozytorium,
  zapisany wyłącznie w telefonie). Nowy wynik pojawia się po ok. minucie.
- Automat (bez tokenu): na komputerze działa pętla w tle (`sprawdz_pociagi.ps1 -Petla`,
  Autostart), która co 5 minut w 12:00–19:00 uruchamia `monitor.py` i wypycha `status.json`
  na gałąź `dane` (logowaniem GitHub Desktop). Workflow `dane.yml` odbiera wypchnięcie,
  a `monitor.yml` (workflow_run) publikuje stronę. Cron GitHuba nie uruchamiał się
  niezawodnie, a token w komputerze trzeba by wymieniać razem z telefonem. `monitor.py` sprawdza godzinę
  w Europe/Warsaw i bez `--force` pobiera dane tylko w oknie pracy bieżącego rozkładu
  (do 12.12.2026: 12:00–16:30, od 13.12.2026: 14:00–19:00).
- rozklad-pkp.pl blokuje serwery GitHuba, więc dane pobiera komputer użytkownika
  (self-hosted runner, etykiety `self-hosted, Windows`); GitHub tylko publikuje wynik.
- `monitor.py` czyta listę odjazdów z Konina na rozklad-pkp.pl, przebiegi pociągów
  i zapisuje `status.json`, publikowany razem ze stroną z folderu `site/`.
- Strona odczytuje `status.json` co minutę i sama wylicza, czy pociąg już odjechał.

## Zmiana numerów pociągów
Na początku `monitor.py` jest lista `ROZKLADY`: każdy wpis ma datę „od”, numery pociągów
(w kolejności odjazdu z Konina), godziny pobierania tablicy odjazdów i okno pracy.
Obowiązuje ostatni wpis, którego data „od” już minęła. Przy nowym rozkładzie PKP dopisz wpis.
Test innego dnia: `python monitor.py test.json --force --data 14.12.2026`.

Kafel: odjazd z Konina → przyjazd do Poznania Głównego (rozkładowo), przewoźnik, numer;
pod spodem kropka i wynik. Stacje dopasowywane dokładnie („Konin” ≠ „Konin Zachód”,
„Poznań Główny” ≠ „Poznań Wschód”/„Garbary”).
