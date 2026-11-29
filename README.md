<div align="center">

# VoIP poziv

**Glasovni pozivi između dva računara uz vlastiti signalizacijski protokol i vlastitu implementaciju G.711 kodeka.**

![Python](https://img.shields.io/badge/Python-3.11%2B-3776AB?logo=python&logoColor=white)
![Status](https://img.shields.io/badge/status-u%20razvoju-orange)
![Metodologija](https://img.shields.io/badge/metodologija-Scrum-blue)
![Fakultet](https://img.shields.io/badge/ETF%20Sarajevo-Telekomunikacije-lightgrey)

[Dokumentacija](#dokumentacija) · [Arhitektura](#arhitektura) · [Mapa puta](#mapa-puta) · [Tim](#tim)

</div>

---

## Sadržaj

- [O projektu](#o-projektu)
- [Ključne mogućnosti](#ključne-mogućnosti)
- [Status projekta](#status-projekta)
- [Arhitektura](#arhitektura)
- [Scenarij demonstracije](#scenarij-demonstracije)
- [Tehnologije](#tehnologije)
- [Početak rada](#početak-rada)
- [Dokumentacija](#dokumentacija)
- [Mapa puta](#mapa-puta)
- [Organizacija rada](#organizacija-rada)
- [Tim](#tim)
- [Licenca](#licenca)

---

## O projektu

**VoIP poziv** je studentski projekat iz predmeta **Telekomunikacijski softver inženjering** na Elektrotehničkom fakultetu Univerziteta u Sarajevu (Odsjek za telekomunikacije).

Cilj je razviti VoIP sistem u Pythonu koji omogućava glasovnu komunikaciju između dva korisnika putem računarske mreže. Sistem koristi **vlastiti tekstualni signalizacijski protokol po uzoru na SIP** i **vlastitu implementaciju G.711 kodeka**. Sastoji se od dva klijenta i registrara, a govor se prenosi direktno između klijenata.

## Ključne mogućnosti

- Registracija klijenata na registrar i pronalaženje korisnika po korisničkom imenu
- Uspostavljanje poziva po korisničkom imenu
- Prihvatanje i odbijanje dolaznog poziva
- Čekanje (hold), nastavak i završetak poziva s bilo koje strane
- Obrada izuzetaka: zauzet i neregistrovan korisnik
- Dvosmjerni prenos govora kodiranog G.711 kodekom *(planirano)*

## Status projekta

| Komponenta | Status |
|---|---|
| Projektna dokumentacija (iteracija 1) | ✅ Dostupna |
| Signalizacijski prototip (terminalski) | 🚧 U pripremi |
| G.711 kodek | ⏳ Planirano |
| Prenos govora | ⏳ Planirano |

## Arhitektura

Sistem kombinuje **klijent-server** i **peer-to-peer** pristup. Registrar je centralna komponenta za registraciju i pronalaženje korisnika, a nakon uspostave poziva klijenti direktno razmjenjuju govorne pakete.

```
  ┌────────────┐     signalizacija (vlastiti protokol)     ┌────────────┐
  │  Klijent A │ ────────────────►  Registrar  ◄──────────── │  Klijent B │
  └─────┬──────┘                 korisnik → adresa           └─────┬──────┘
        │                                                          │
        └────────  govor: G.711, paketi od 20 ms, direktno  ───────┘
```

- **Registrar** evidentira korisnike i njihove mrežne adrese te učestvuje u signalizaciji. Planiran je u Docker kontejneru.
- **Klijent** ima mašinu stanja za signalizaciju, G.711 kodiranje i dekodiranje, govorne pakete i bafer za mikrofon i zvučnik. Ista aplikacija pokreće se za oba učesnika.
- **Govorni tok** ide direktno između klijenata, bez registrara.

Detalji su u dokumentu [Osnovna arhitektura sistema](docs/osnovna_arhitektura_sistema.pdf).

## Scenarij demonstracije

Demonstracija koristi jedan registrar i dva klijenta u zasebnim terminalima.

1. Oba klijenta se registruju na registrar.
2. Prvi klijent poziva drugog po korisničkom imenu, a na drugom se prikazuje zvonjenje.
3. Drugi klijent u odvojenim pokušajima **odbija** i **prihvata** poziv.
4. U prihvaćenom pozivu oba klijenta prikazuju promjene pri **čekanju**, **nastavku** i **završetku** poziva.
5. Provjeravaju se ishodi za **zauzetog** i **neregistrovanog** korisnika.

## Tehnologije

| Oblast | Tehnologija |
|---|---|
| Programski jezik | Python 3.11+ |
| Registrar | Docker |
| Dokumentacija | LaTeX |
| Verzioniranje i saradnja | Git, GitHub, GitHub Projects |

## Početak rada

> Prototip je u izradi. Trenutno su dostupni projektni dokumenti.

**Preduslovi:** Python 3.11+ i Git.

```bash
git clone https://github.com/juusaa/VoIP-poziv-main.git
cd VoIP-poziv-main
```

Naredbe za pokretanje registrara, klijenata i testova bit će dodane uz prototip.

## Dokumentacija

| Dokument | Opis |
|---|---|
| [Vizija proizvoda](docs/vizija_proizvoda.pdf) | Ciljna grupa, problemi koje proizvod rješava, kriteriji uspjeha |
| [Funkcionalni zahtjevi](docs/funkcionalni_zahtjevi.pdf) ([LaTeX](docs/funkcionalni_zahtjevi.tex)) | Očekivano ponašanje sistema i granice obima |
| [Osnovna arhitektura sistema](docs/osnovna_arhitektura_sistema.pdf) | Komponente i njihove veze |
| [Korisničke priče](docs/korisnicke_price.pdf) | Zahtjevi iz perspektive korisnika |
| [Kriteriji prihvatanja](docs/kriteriji_prihvatanja.pdf) | Uslovi za završenost funkcionalnosti i način provjere |

## Mapa puta

Razvoj je organizovan kroz sedam iteracija (sprintova).

| Iteracija | Sadržaj | Status |
|---|---|---|
| 1 | Proizvod, Scrum i Git | ✅ Završeno |
| 2–7 | Registracija korisnika, signalizacija, uspostavljanje poziva, prenos govora, testiranje i završna integracija | ⏳ Planirano |

**Product Backlog (početna procjena, 24 Story Pointa)**

| Oznaka | Korisnička priča | SP |
|---|---|---|
| US-01 | Registracija korisnika | 3 |
| US-02 | Uspostavljanje poziva | 5 |
| US-03 | Prihvatanje i odbijanje poziva | 5 |
| US-04 | Dvosmjerni prenos zvuka | 8 |
| US-05 | Završetak poziva | 3 |

## Organizacija rada

Rad je organizovan prema **Scrum** metodologiji. Zadaci se prate na GitHub Projects tabli *TSI-VoIP poziv* ([Product Backlog](https://github.com/users/ihadzihasa/projects/1), pristup za članove tima) sa statusima To Do, In Progress i Done.

- `main` je stabilna grana i u nju se ne radi direktno.
- Za svaku korisničku priču koristi se zasebna radna grana.
- Promjene se predaju putem **pull requesta** povezanog s odgovarajućim issueom.
- Prije spajanja u `main` pull request pregleda barem jedan član tima.

## Tim

| Član | GitHub | Uloga |
|---|---|---|
| Ilda Hadzihasanovic | [@ihadzihasa](https://github.com/ihadzihasa) | Scrum Master: koordinacija tima, praćenje zadataka, dnevnik rada |
| Azel Kuldija | [@akuldija1](https://github.com/akuldija1) | Vizija proizvoda |
| Senahid Behmen | [@S3nah1D](https://github.com/S3nah1D) | Analiza funkcionalnih zahtjeva |
| Erma Osmanovic | [@eosmanovic1](https://github.com/eosmanovic1) | Korisničke priče |
| Lamija Katica | [@lkatica1](https://github.com/lkatica1) | Kriteriji prihvatanja |
| Omar Basic | [@obasic1](https://github.com/obasic1) | Osnovna arhitektura sistema |
| Amer Jusic | [@juusaa](https://github.com/juusaa) | GitHub repozitorij i README |

## Licenca

Projekat je izrađen u obrazovne svrhe. Licenca još nije određena.
