# Pociągi przez Konin

Monitor opóźnień pociągów przez Konin jako aplikacja na telefon (PWA na GitHub Pages).

Strona: https://konradgorny-blip.github.io/Train-monitor-Konin/

## Jak to działa
- Przycisk „Sprawdź teraz” w aplikacji uruchamia `.github/workflows/monitor.yml` przez API GitHuba
  (token fine-grained z uprawnieniem Actions: Read and write tylko do tego repozytorium,
  zapisany wyłącznie w telefonie). Nowy wynik pojawia się po ok. minucie.
- Co 5 minut w 12:00–16:30 workflow zleca zadanie Windows `Pociagi_Konin_Co5min` na komputerze
  z runnerem (cron GitHuba nie uruchamiał się niezawodnie). `monitor.py` sprawdza godzinę
  w Europe/Warsaw i bez `--force` pobiera dane tylko w oknie 12:00–16:30.
- rozklad-pkp.pl blokuje serwery GitHuba, więc dane pobiera komputer użytkownika
  (self-hosted runner, etykiety `self-hosted, Windows`); GitHub tylko publikuje wynik.
- `monitor.py` czyta listę odjazdów z Konina na rozklad-pkp.pl, przebiegi pociągów
  i zapisuje `status.json`, publikowany razem ze stroną z folderu `site/`.
- Strona odczytuje `status.json` co minutę i sama wylicza, czy pociąg już odjechał.

## Zmiana numerów pociągów
Edytuj listę `POCIAGI` na początku `monitor.py` (kolejność = kolejność przyjazdów do Konina).
