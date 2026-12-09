---
icon: lucide/list
---

# Waardenlijsten

Overzicht van alle gecodeerde waarden in de bekostigingsbestanden.

!!! info "Wat de pipeline controleert"
    De ingest toetst elk veld van RO en GRONDSLAG aan een waardedomein uit
    `metadata/waardenlijsten.toml`, of legt vast waarom niet (`[geen_domein]`,
    #288). Een waarde buiten het domein staat in `quality.json` →
    `domeinafwijkingen`; `domeindekking` telt per levering de velden per soort.
    Voor **Reden uitschrijving** en **Leerroute** controleert de pipeline alleen
    het formaat (1–2 cijfers, resp. maximaal 3 tekens), niet de PvE-lijst. De
    lijsten in die secties zijn informatief.

---

## Niveau

Geldt voor: `ISP.Niveau`, `DIP.Niveau`, `BID.Niveau`, `TBGI.Niveau`

| Waarde | Betekenis |
|---|---|
| `MBO-1` | MBO Assistent / Entreeopleiding |
| `MBO-2` | MBO Basisberoepsopleiding |
| `MBO-3` | MBO Vakopleiding |
| `MBO-4` | MBO Middenkaderopleiding of Specialistenopleiding |

---

## Leertraject

Geldt voor: `ISP.Leertraject`, `TBGI.Leertraject`

| Waarde | Betekenis | Geldig van | Geldig t/m |
|---|---|---|---|
| `BOL` | Beroepsopleidende leerweg | 01-08-1997 | — |
| `BOL_DT` | Beroepsopleidende leerweg in deeltijd | 01-08-1997 | 31-07-2023 |
| `BBL` | Beroepsbegeleidende leerweg | 01-08-1997 | — |
| `OVO` | Overig onderwijs | 01-08-1997 | — |
| `EX` | Examendeelnemer | 01-08-1997 | — |
| `ODT` | Overig onderwijs niet-diploma gericht | 01-01-2019 | — |
| `LBD` | Loopbaanbegeleidende leerweg deel | 01-08-2027 | — |
| `LBV` | Loopbaanbegeleidende leerweg volledig | 01-08-2027 | — |

Bron: PvE MBO-instelling 4.9.1, §10.1.5.2 (p. 84–85). §16.6 (TBG-i) noemt
`LBD` en `LBV` nog niet; de pipeline gebruikt voor TBG-i dezelfde lijst (#463).

!!! info "BOL vs BBL"
    - **BOL** (Beroepsopleidende leerweg): student volgt onderwijs op school, met stage. Factor is hoger dan BBL.
    - **BBL** (Beroepsbegeleidende leerweg): student werkt bij leerbedrijf en gaat 1 dag per week naar school. Vereist BPV-overeenkomst.

De pipeline toetst deze periodes op `DatumBegin` (ISP) of `Teldatum` (TBG-i); een waarde buiten haar periode staat in `quality.json` als `buiten_geldigheid` (#325).

!!! note "OVO en ODT na 01-08-2027"
    Het PvE (p. 82) staat `OVO` en `ODT` alleen toe bij een inschrijfdatum vóór
    01-08-2027. Dat is een berichtcontrole van DUO, geen einddatum in de
    waardenlijst. Daarom hebben `OVO` en `ODT` hier geen einddatum, en toetst de
    pipeline deze regel niet.

!!! info "LBD en LBV tellen niet mee in de indicatorpopulatie"
    De indicatorpopulatie (JR/DR) laat `OVO` en `ODT` weg (bijlage 3 van de
    toelichting onderwijsresultaten) en, als hun opvolgers, ook `LBD` en `LBV`
    (`buiten_indicatorpopulatie` in `waardenlijsten.toml`; besluit #464). Ze
    zijn altijd niet-bekostigd en gelden pas vanaf 01-08-2027, dus er is nog
    geen effect op bestaande uitkomsten.

---

## Leerroute

Geldt voor: `ISP.Leerroute`

| Waarde | Betekenis | Geldig van |
|---|---|---|
| `DLR` | De student volgt de doorlopende leerroute | 01-08-2020 |
| `GLR` | De student volgt de geïntegreerde leerroute | 01-08-2020 |

Bron: PvE MBO-instelling 4.9.1, §10.1.5.2 (p. 85). Voor dit veld
controleert de pipeline alleen het formaat (maximaal 3 letters of cijfers,
`domein.leerroute` in `waardenlijsten.toml`), niet of de waarde in deze lijst
staat (#468).

---

## Leerroutefase

Geldt voor: `ISP.Leerroutefase`, `TBGI.Leerroutefase`

| Waarde | Betekenis | Geldig van |
|---|---|---|
| `VO` | Het onderwijs wordt gevolgd in de VO-fase | 01-08-2020 |
| `MBO` | Het onderwijs wordt gevolgd in de MBO-fase | 01-08-2020 |

---

## Geslacht

Geldt voor: `PER.Geslacht`

| Waarde | Betekenis |
|---|---|
| `M` | Man |
| `V` | Vrouw |
| `O` | Vastgesteld onbekend |

---

## Reden uitschrijving

Geldt voor: `ISG.RedenUitschrijving`

| Waarde | Betekenis | Geldig van |
|---|---|---|
| `01` | Persoonsgebonden, geen invloed | 01-08-1997 |
| `02` | Persoonsgebonden, geen invloed op oorzaak, wel opvang | 01-08-1997 |
| `03` | Instellingsgebonden factoren | 01-08-1997 |
| `04` | Studie- en beroepskeuze gebonden factoren | 01-08-1997 |
| `05` | Arbeidsmarkt- en (externe) omgevingsfactoren | 01-08-1997 |
| `06` | Zonder diploma, maar wel succesvol | 01-08-1997 |
| `07` | Onbekend | 01-08-1997 |
| `08` | Geen uitval | 01-08-1997 |
| `09` | Niet voldaan aan betalingsverplichting | 01-08-1997 |
| `10` | Verwijderd | 01-01-2026 |

Bron: PvE MBO-instelling 4.9.2, §10.1.5.2 (p. 84), lijst "Reden uitstroom".
Geen van de codes heeft een einddatum. Voor dit veld controleert de pipeline
alleen het formaat (1–2 cijfers, `domein.reden_uitschrijving` in
`waardenlijsten.toml`), niet of de code in deze lijst staat (#468). Niet alle
codes komen in de demo-data voor.

---

## Status bepaling bekostigingsstatus

Geldt voor: `BII`, `BID`, `TBGI.StatusBepalingBekostigingsstatus`

| Waarde | Betekenis |
|---|---|
| `V` | Voorlopig – berekening kan nog wijzigen |
| `D` | Definitief – bekostiging is vastgesteld |

---

## Bekostiging (VLP GRONDSLAG)

Geldt voor: `VLP.Bekostiging` in GRONDSLAG IP MBO

| Waarde | Betekenis |
|---|---|
| `V` | Voorlopige bekostigingslevering |
| `D` | Definitieve bekostigingslevering |

---

## Indicatie bekostigbaar

Geldt voor: `ISP.IndicatieBekostigbaar`, `DIP.IndicatieBekostigbaar`

| Waarde (RO) | Waarde (GRONDSLAG) | Waarde (TBGI) | Betekenis |
|---|---|---|---|
| `J` | `1` | `true` | Instelling vraagt bekostiging aan |
| `N` | `0` | `false` | Instelling vraagt geen bekostiging aan |

> Na de decode-fase worden alle varianten genormaliseerd naar `"J"`/`"N"`.

---

## Certificaat (KZD, AMO)

| Waarde (RO) | Waarde (GRONDSLAG) | Betekenis |
|---|---|---|
| `J` | `1` | Certificaat uitgereikt |
| `N` | `0` | Geen certificaat |

---

## Resultaat keuzedeel (KZD)

| Waarde (RO) | Waarde (GRONDSLAG) | Betekenis |
|---|---|---|
| `Behaald` | `BEHAALD` | Keuzedeel met goed gevolg afgerond |
| `Niet behaald` | `NIET BEHAALD` | Keuzedeel niet gehaald |

---

## Vrijstelling generiek examenonderdeel (GEO)

Geldt voor: `GEO.VrijstellingGeneriekExamenonderdeel`

| Waarde | Betekenis |
|---|---|
| `MBO` | Vrijstelling op grond van eerder behaald MBO-diploma |
| `HBO` | Vrijstelling op grond van eerder behaald HBO-diploma |
| `VWO` | Vrijstelling op grond van eerder behaald VWO-diploma |
| `KZDL` | Vrijstelling op grond van keuzedelen landelijk |

*(niet uitputtend; actuele lijst in DUO-registratiestandaard)*

---

## Niveauwaarden hoogst bekostigde diploma

Geldt voor: `TBGI.NiveauHoogstBekostigdeDiploma`, `BID.NiveauHoogstBekostigdeDiploma`

Zelfde waardenlijst als [Niveau](#niveau), plus leeg (student heeft nog geen eerder bekostigd diploma).
