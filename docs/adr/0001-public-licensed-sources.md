# 1. Public, licensed sources only

Date: 2026-12-13. Status: accepted.

## Context
Lead lists are often scraped from directories whose terms forbid it, or from sites behind logins. That puts the client at legal risk and breaks when the site adds bot protection.

## Options
| Option | For | Against |
|---|---|---|
| Scrape directories (Yelp, Google Maps, Yellow Pages) | Many records | Terms forbid it, CAPTCHAs, unstable HTML |
| Paid data vendors | Clean, large | Cost, licensing per seat, not reproducible here |
| **OpenStreetMap (ODbL) + Wikidata (CC0) + company websites + client CSV** | Clear licenses, stable APIs | Fewer records per area, needs enrichment |

## Decision
Overpass and Wikidata as discovery sources; each record keeps its license. Company websites only for contact facts, with robots.txt, 1 request per second per host, and no bypass of CAPTCHAs or bot protection (403 or a challenge page goes to dead letters).

## Consequences
- The Excel file carries a Sources sheet with ODbL attribution.
- Coverage depends on the area; a client CSV can be added to any run.
- Sources: [Overpass API usage](https://wiki.openstreetmap.org/wiki/Overpass_API), [ODbL](https://opendatacommons.org/licenses/odbl/), [Wikidata licensing](https://www.wikidata.org/wiki/Wikidata:Licensing).
