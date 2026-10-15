# JAPAC domain notes — data centres, water, power and permission

> What you need to know about how data centres get sited across Japan and Asia
> Pacific, so the product is credible and you can hold a conversation with a
> finale jury in Singapore. India is covered in most depth because it is our
> build region.
> **Last updated:** 2026-09-18
>
> **Confidence labels:** facts marked *(source)* were checked against a
> published source listed at the end. Items marked **UNVERIFIED** came from
> reviews or general knowledge and need checking before they go on a slide.

---

## Water and cooling basics

**Why data centres use water.** Servers turn almost all their electricity into
heat, which has to be rejected outdoors. The cheapest way in energy terms is to
evaporate water (cooling towers, adiabatic/evaporative coolers): evaporation
carries heat away. The trade is always **water vs electricity**.

| Approach | Water | Electricity | Notes |
|---|---|---|---|
| Evaporative / cooling towers | High | Low | Most common for large sites |
| Adiabatic assist (hybrid) | Medium, seasonal | Medium | Evaporates only on hot days |
| Air-cooled / dry chillers | Near zero on site | Higher | Water use moves to the power plant (below) |
| Liquid cooling (direct-to-chip, immersion) | Depends on heat rejection | Efficient at high density | Required for dense AI racks; still needs heat rejection |

**Humidity matters.** Evaporative cooling works by the gap between the air
temperature and the *wet-bulb* temperature (the lowest temperature evaporation
can reach). In hot, humid climates — coastal India, Southeast Asia, monsoon
seasons — that gap shrinks, so evaporative cooling gets less effective just when
it's needed. The Thane facility was reported to switch to water-based
evaporative cooling above 29.4 °C, a threshold local temperatures often exceed
*(Whalesbook)*.

**Direct vs indirect water.** Water evaporated on site is *direct*. Water
consumed by the power plants supplying the site is *indirect*. Thermal (coal,
gas) generation consumes significant water per kWh, so switching a site to dry
cooling raises electricity use and can shift water use to the grid. Specific
litres-per-kWh figures: **UNVERIFIED** — source one before quoting.

**The two metrics everyone quotes**
- **PUE** (power usage effectiveness) = total facility energy ÷ IT energy.
  1.0 is perfect. Singapore's DC-CFA2 required ≤ 1.25 at full IT load *(IMDA/EDB)*.
- **WUE** (water usage effectiveness) = site water (litres) ÷ IT energy (kWh).
  Johor set a WUE threshold of 1.8, reported as the same standard as Singapore
  *(NST)*.

**Water stress, precisely.** WRI Aqueduct's *baseline water stress* is the ratio
of total water withdrawals to available renewable surface and groundwater
supply in a sub-basin. Categories: low (<10%), low–medium (10–20%), medium–high
(20–40%), high (40–80%), extremely high (>80%). Future projections come in
optimistic, business-as-usual and pessimistic scenarios for 2030, 2050 and 2080.
Basin-scale: good for screening a region, not for certifying a parcel.

**Reclaimed water** (treated wastewater) is the direction regulation is moving:
Singapore's NEWater, Johor's reclaimed-water requirement, and Maharashtra's
announced intent to mandate recycled water for data-centre cooling.

---

## The regional pattern in one table

What binds first differs by country. This matters for how far our water-centred
product travels.

| Market | Binding constraint | Regulatory posture (2026) |
|---|---|---|
| India | Water, then power | Incentive-led; rules on water and siting now forming |
| Singapore | Land, energy, carbon | Tight, capacity allocated by competitive call |
| Malaysia (Johor) | Water, power | Approvals tightened; water efficiency enforced |
| Japan | Power grid | Government steering sites to regions with spare power |
| South Korea | Power grid | Capital-region grid approvals nearly closed; new law favours regions |
| Taiwan | Power grid | No large new sites in the north |
| Australia | Power and water | National standards on energy, water and siting coming |

**Honest implication for our product:** our checks fit India, Johor and
Australia strongly. In Japan, Korea and Taiwan the first question is grid
access. v1 checks grid *proximity*: distance to high-voltage substations,
redundancy and planned upgrades. It does not check *available capacity*, which
isn't public. In those markets, codified rules such as Korea's grid impact
assessment and Taiwan's northern 5 MW limit would become stage-1 rules in their
region packs. Say so if asked.

---

## India

### Market and water

- More than half of India's data centres sit in water-stressed regions; 75% of
  facilities (278) are in five states — Maharashtra, Tamil Nadu, Karnataka,
  Telangana and Uttar Pradesh *(WRI India)*.
- Industry estimate: data-centre water use ~150 billion litres in 2025, rising to
  nearly 358 billion litres by 2030 *(WRI India, citing industry)*. One review
  gave 258 billion — the published figure is 358.
- Mumbai Metropolitan Region (Navi Mumbai, Thane, Panvel) is the largest hub. The
  share of national capacity cited in reviews (~55%) is **UNVERIFIED**.

### Climate commitments

India's NDC for 2031–2035, approved by Cabinet and submitted to the UNFCCC in
April 2026 *(PIB, UNFCCC)*:
- Reduce emissions intensity of GDP by 47% from 2005 levels by 2035.
- 60% of installed electric capacity from non-fossil sources by 2035 (52.57%
  reached by February 2026).
- Additional carbon sink of 3.5–4.0 billion tonnes CO₂e through forest and tree
  cover by 2035.
- Consistent with net zero by 2070.

**How it bears on a data centre:** a large new load's power sourcing (renewable
PPAs, open access, on-site solar) either supports the non-fossil trajectory or
works against it. Land clearing touches the forest-sink target. These are
interpretive links — the policy agent's job, with citations.

### State policy

- **Maharashtra.** Permanent electricity-duty exemption and power-tariff
  subsidy for data centres; MIDC industrial areas get commitments of
  uninterrupted water supply; water recycling encouraged *(Schneider Electric,
  FPJ)*. A dedicated data-centre policy/SOP is being drafted by the Maharashtra
  Pollution Control Board with IIT Bombay, expected to cover residential buffer
  zones, mandatory recycled/treated wastewater for cooling, low-frequency noise
  and local heat — **announced, not enacted** *(Free Press Journal)*. Catalyst:
  the Thane (Balkum) protests.
- **Tamil Nadu.** Data Centre Policy 2021: five-year electricity-tax waiver and
  reduced open-access charges; no water provisions *(Schneider Electric)*.
  Chennai's 2019 water crisis is the backdrop: "policy availability and physical
  availability are not the same." Other incentive details cited in reviews
  (stamp duty, dual grid above 50 MW) are **UNVERIFIED**.
- **Uttar Pradesh.** A Data Centre Policy 2026 exists *(IMPRI)*. Not reviewed.
- **Karnataka, Telangana.** Major hubs (Bengaluru, Hyderabad); policies not
  reviewed here.

### India: approvals and where evidence lives

This is what makes the community and policy agents credible. It also corrects
one review, which assumed data-centre public-hearing transcripts would be
plentiful.

| Approval | Who | What it means for us |
|---|---|---|
| Environmental Clearance (EC) under EIA Notification 2006 | State SEIAA on advice of the State Expert Appraisal Committee (SEAC) | Data centres are not a named sector; they typically enter as **building and construction projects**, which are generally **exempt from public hearings** — **verify** for your projects. SEAC **minutes** are public and record project details such as water demand. |
| Consent to Establish / Operate | State Pollution Control Board | Covers Water and Air Acts; diesel generator sets and effluent. |
| Groundwater No Objection Certificate | Central Ground Water Authority | Needed to extract groundwater. Areas are categorised safe / semi-critical / critical / over-exploited — much finer than Aqueduct basins. **High-value layer if block-level data can be obtained.** |
| Coastal Regulation Zone clearance | State coastal zone authority | Relevant for coastal MMR and Chennai sites. |
| Municipal water allocation | City corporation | Where the actual water number often appears. |

**Where evidence lives:** PARIVESH (the environment ministry's clearance portal:
EC, forest, wildlife and CRZ applications and documents), SEAC/SEIAA meeting
minutes, public-hearing records of *nearby industrial projects* (not usually the
data centre itself), municipal records, local news, residents' associations.

### Land rules that decide sites around Mumbai

- **Mangroves.** Under a 2018 Bombay High Court judgment (PIL 87 of 2006), all
  mangroves in Maharashtra, on government or private land, are treated as
  forest with a 50 m no-construction buffer. For mangrove areas of 1,000 m² or
  more, the buffer is CRZ-IA *(1acre.in summary; Bombay High Court)*. Creek-side
  MMR land is exactly where this bites. Mangroves also buffer the region against
  floods, which links the flood and power stories *(The Wire)*.
- **Eco-sensitive zones (ESZs).** In June 2022 the Supreme Court ordered a
  minimum 1 km ESZ around every protected area. In April 2023 it modified that:
  ESZs are now specific to each protected area, not uniform. Older national
  guidance (the National Wildlife Action Plan 2002–2016) pointed states to land
  within 10 km of national parks and sanctuaries *(SCC Online, Cyril Amarchand
  Mangaldas)*.
  - **Zones regulate; they don't ban.** A typical notification prohibits
    mining, quarrying and some polluting industries, and *regulates*
    construction and infrastructure. Our exclusion inside a notified zone is a
    conservative screening choice, and the dossier says so.
  - **Notified zones near Mumbai** (from an external review; not verified
    against the gazette notifications, and for the hackathon they won't be: D37):

    | Protected area | Status | Extent |
    |---|---|---|
    | Sanjay Gandhi NP | Final, 5 Dec 2016 | 59.46 km²; 100 m–4 km from the boundary |
    | Thane Creek Flamingo Sanctuary | Final, 2021 | 48.32 km²; 0–3.89 km, across Mumbai, Thane and Navi Mumbai; reportedly reaches the Navi Mumbai mangroves where data centres cluster |
    | Tungareshwar WLS | Final (approved Aug 2019) | Palghar |
    | Tansa WLS | Final (2019) | 490.29 km²; 250 m–9 km; 156 villages |
    | Karnala WLS | Final notification exists | Confirm date and extent |
    | Phansad, Bhimashankar, Kalsubai-Harishchandragad | Not yet checked | — |

  - **Boundaries** come as maps and coordinate annexures in the gazette, not as
    map files. For the hackathon we use OpenStreetMap's shapes as mapped instead
    of tracing them (D37). PARIVESH 2.0 has a GIS module that checks
    against these zones, but no public download: use it as a cross-check only.
  - **Other area notifications:** the Western Ghats Ecologically Sensitive Area
    is still a draft (reportedly reissued a 7th time in July 2026, with
    Maharashtra seeking exclusion of 378 villages), so it's a flag, not a rule.
    Dahanu Taluka (1991) and Matheran (2003) are older notified eco-sensitive
    areas; verify, and flag them if candidates fall there.
- **Forest land.** Building on legally designated forest needs forest clearance
  and, where forest rights are recognised, gram sabha consent under the Forest
  Rights Act. Satellite tree cover is not legal forest status, so it's a flag,
  not an exclusion.

### Power in Maharashtra

- A hyperscale data centre needs dedicated 132–220 kV connections, ideally
  redundant feeds from separate substations *(aakashx field guide)*.
- MSETCL runs roughly 700 substations, about 240 of them at 220 kV (per an
  external review citing Power Line Magazine; verify). The state transmission
  utility publishes a 10-year plan (2024–34) with planned substations and lines
  by year, and appendices listing existing substations by zone
  *(mahatransco.in)*.
- MSETCL's "Final Cluster data" PDF (2022) is **not** a substation list. It
  gives indicative capacity for *generators to inject power* at ~60
  renewable-energy cluster substations, with no connection guarantee.
  Feasibility needs an application and a load-flow study, under the state RE
  policy and MERC's 2016 Open Access Regulations. A data centre is a load, which
  is a different study. Never present its numbers as spare capacity.
- For substation locations, OpenStreetMap (`power=substation` with voltage tags)
  is the practical source. Check its completeness around MMR against the STU
  plan.
- The state regulator approved a 400/220 kV GIS substation at Ambernath for a
  green data-centre park, connecting ~3 GW of planned data-centre load in MMR,
  funded by developers through a dedicated distribution facility
  *(Saur Energy)*.
- Renewable power is mostly bought, not generated on site: India's Green Energy
  Open Access Rules 2022 cut the open-access threshold from 1 MW to 100 kW.
  Captive and group-captive routes lower costs in high-surcharge states like
  Maharashtra *(Invest India, IEEFA)*.

### The Thane (Balkum) case — use it carefully

Residents' group WakeUp Thanekars challenged conflicting water figures for an
Amazon data centre in Balkum: ~10,000 litres/day in the company's fact sheet,
125 KLD in an August 2025 SEAC filing, and 12 MLD allocated by Thane Municipal
Corporation *(Whalesbook)*. Residents also raised the evaporative-cooling
threshold, noise and heat.

**Why it matters to the product:** it is a real example of *conflicting
official evidence*, which is exactly what the community agent should flag rather
than resolve silently. **How to use it:** as a public-record precedent for the
concerns a new site in the region will meet — not as an attack on one company,
and not by scoring that company's site.

### Andhra Pradesh — Visakhapatnam (candidate second region, not v1)

- Google is investing about $15B over 2026–2030 in an AI hub near
  Visakhapatnam: three campuses approaching 1 GW, built with AdaniConneX and
  Nxtra, plus three subsea cable landings. Construction began at Tarluvada on
  28 April 2026; the first phase is expected around late 2028 *(Google, Google
  Cloud press, CRN Asia)*.
- Andhra Pradesh Data Center Policy 4.0 (2024–29); a state target of 6 GW by
  2029. Operators say they'll mostly use industrial wastewater, treated sewage
  or desalinated water *(TeamLease RegTech, Mongabay)*.
- The coast is cyclone-exposed: Hudhud hit Visakhapatnam in 2014, and Cyclone
  Montha struck the Andhra coast in October 2025 *(All India Radio News)*.
- Visakhapatnam is emerging as India's third subsea-cable hub after Mumbai and
  Chennai.
- **Rule for us:** never analyse or score Google's own campus. If this region is
  built later, frame it as "where the next wave of capacity in this corridor
  goes".

---

## Singapore

- Moratorium on new data centres 2019–2022, then capacity released through
  competitive calls.
- **DC-CFA2**, launched 1 December 2025 by EDB and IMDA: at least 200 MW;
  proposals closed 31 March 2026 *(IMDA, DCD)*. Requirements included at least
  50% green energy, BCA-IMDA Green Mark for Data Centres 2024 Platinum, PUE ≤ 1.25
  at 100% IT load, and compliance with SS 715:2025 on IT-equipment efficiency
  *(Morgan Lewis, Withers)*. Four proposals were selected and provisionally
  allocated 200 MW *(EDB)*.
- Scarcity in Singapore pushes demand into Johor (Malaysia) and Batam
  (Indonesia) — the "growth triangle" every Singapore judge will know.

---

## Malaysia — Johor

- Johor's boom is largely Singapore overflow. The state has tightened approvals
  on water grounds *(Bloomberg, Nov 2025; NST, Jan 2026)*:
  - Stopped approving the highest-water-use categories, reported as "Tier 1 and
    Tier 2" and drawing up to ~50 million litres/day. This is a water-use
    classification as reported, not the Uptime Institute tier ratings — confirm.
  - A state technical committee reviews each project's power and water demand,
    utility limits, zone and water-use efficiency.
  - WUE threshold of 1.8; meeting it does not guarantee approval if local water
    is insufficient.
  - Data centres must use reclaimed water from Syarikat Air Johor and be located
    away from housing estates and commercial areas.

**Why this matters to us:** Johor's rules are the most *codifiable* in the
region — thresholds, source requirements and distance rules map directly onto
our deterministic stage 1. A Johor region pack would demonstrate portability to
a Singapore jury. Treat it as a finale-stage extension, not v1 scope.

---

## Japan

- Roughly 90% of data centres are clustered around Tokyo and Osaka.
- The government's **Watt-Bit Collaboration** is steering new compute toward
  Hokkaido, Tohoku, Chubu and Kyushu, where renewables, land and grid headroom
  exist *(JLL, W.Media, Eco-Business)*.
- Japan's grid is split among regional utilities with limited interconnection,
  so power in Hokkaido or Kyushu cannot easily reach Tokyo. Hokkaido's grid is
  already strained by new projects.
- Urban opposition is growing in dense cities *(Japan Today)*. Seismic risk is a
  standard siting factor.

---

## South Korea

- ~59% of national capacity is in the Seoul Metropolitan Area.
- A mandatory Power Grid Impact Assessment for data centres over 10 MW was
  introduced in 2024. Of 736 applications between August 2024 and March 2026,
  the approval rate in the capital region was 1.9%, with one approval inside
  Seoul *(HRnetOne, Cushman & Wakefield)*.
- **AI Data Centre Special Act (May 2026)** designates AI data centres as
  national strategic facilities, with integrated, faster approvals for projects
  outside the Seoul area. In August 2026 the government announced 11 electricity
  zones to lower costs for AI data centres *(Tech Times, Aju Press)*.

---

## Taiwan

- Taipower stopped supplying new data centres over 5 MW north of Taoyuan, citing
  transmission constraints (reported 2024; earlier suspension of applications
  reported from September 2023) *(Bloomberg, DCD, Reccessary)*.
- Facilities over 5 MW face energy-efficiency reviews. Taoyuan is considering an
  AI computing centre that would need the northern limit lifted (2026).

---

## Australia

- NSW had 44 data centres in the pipeline totalling 11.4 GW as of 31 March 2026,
  though only ~1.2 GW of additional load is expected in Sydney by 2030.
- Sydney Water estimates data centres could be 15–20% of Sydney's total water
  supply by 2035; single applications have requested up to 40 million litres/day.
- AEMO forecasts data-centre electricity demand on the National Electricity
  Market rising from ~5 TWh to ~34 TWh a year by 2035–36.
- National Cabinet agreed on 26 August 2026 to draft mandatory national
  standards covering data-centre energy, water and siting, with legislation
  targeted for early 2027. NSW published Data Centre Guidelines in August 2026
  *(Climate Council, Smart Water Magazine, AEMO, Infrastructure NSW)*.

---

## Others (not researched in depth)

Indonesia (Jakarta; Batam next to Singapore), Thailand (investment incentives,
Eastern Economic Corridor), Vietnam, the Philippines and New Zealand are active
or emerging markets. Treat anything said about them as **UNVERIFIED** until
researched.

---

## What this means for the product

**Region packs.** The engine is not India-specific; the data is. A region pack
bundles: boundary, deterministic layers, codified rules, policy corpus, community
source list, languages. v1 ships one pack (one Indian state). Adding a region is
adding a pack, not changing the engine — that is the portability claim, and it
is only credible if the code really is structured that way.

Packs are produced by the onboarding pipeline ([onboarding.md](onboarding.md)).
This file is effectively the scout's briefing: the differences between
countries described here (which data is public, who regulates water and grid,
which languages the evidence is in) are what each region's *recipe* records.
Two examples: India restricts its national protected areas from the public
WDPA, so India's recipe takes them from OpenStreetMap; Johor's protected areas
may come straight from WDPA, to be confirmed with known-answer points.

**Deterministic vs interpretive rules across JAPAC**

| Rule | Where | Type |
|---|---|---|
| WUE ≤ 1.8, reclaimed water, distance from housing | Johor | Deterministic (stage 1) |
| PUE ≤ 1.25, ≥ 50% green energy | Singapore (DC-CFA2) | Deterministic |
| No > 5 MW north of Taoyuan | Taiwan | Deterministic |
| Grid impact assessment > 10 MW in capital region | Korea | Deterministic trigger, uncertain outcome |
| Residential buffer, recycled water | Maharashtra | **Anticipated** — model as a scenario, label clearly |
| NDC alignment, incentive conditions, community concerns | India | Interpretive (agents + citations) |

**Scenario idea grounded in reality:** "Apply Maharashtra's anticipated SOP"
as a toggle — recycled water mandatory, residential buffer applied — and show
which sites survive. It demonstrates the product handling policy in motion, as
long as it is labelled as anticipated rather than law.

**For the Singapore finale:** the jury will know the Singapore–Johor–Batam
triangle intimately. A working Johor pack (or even a convincing slide showing
Johor's rules as stage-1 configuration) is the strongest local-relevance move
available — if the organisers allow changes after submission (sprint board,
phase 6).

---

## Glossary

| Term | Meaning |
|---|---|
| Hyperscale | Very large campus (tens to hundreds of MW) run by or for a cloud provider |
| MW IT load | Power available to servers, excluding cooling overhead |
| PUE / WUE | Energy and water efficiency ratios (above) |
| KLD / MLD | Kilolitres per day / million litres per day |
| EC | Environmental Clearance (India, EIA Notification 2006) |
| SEAC / SEIAA | State Expert Appraisal Committee / State Environment Impact Assessment Authority |
| CTE / CTO | Consent to Establish / Operate from the State Pollution Control Board |
| CGWA | Central Ground Water Authority (groundwater NOCs) |
| CRZ | Coastal Regulation Zone |
| MIDC | Maharashtra Industrial Development Corporation (industrial estates) |
| NDC | Nationally Determined Contribution under the Paris Agreement |
| PGIA | Power Grid Impact Assessment (Korea) |
| DC-CFA | Singapore's Data Centre Call for Application |
| Ramsar site | Wetland of international importance under the Ramsar Convention |
| WDPA | World Database on Protected Areas |

---

## Sources

- WRI India — [More than half of India's data centres are in water-stressed regions](https://wri-india.org/data/more-half-indias-data-centres-are-water-stressed-regions)
- PIB — [Cabinet approves India's NDC 2031–2035](https://www.pib.gov.in/PressReleasePage.aspx?PRID=2245209&reg=3&lang=1); UNFCCC — [India NDC 2031–35 (PDF)](https://unfccc.int/sites/default/files/2026-04/INDIA%20NDC%202031-35.pdf)
- Free Press Journal — [Maharashtra to soon have a data centre policy](https://www.freepressjournal.in/mumbai/maharashtra-to-soon-have-a-data-centre-policy-to-regulate-sites-water-consumption-noise-pollution-heat-generation)
- Schneider Electric — [How state policies change cooling decisions across India's data centre hubs](https://blog.se.com/datacenter/2026/09/15/how-state-policies-change-cooling-decisions-across-indias-data-centre-hubs/)
- IMPRI — [Uttar Pradesh Data Centre Policy 2026](https://www.impriindia.com/insights/policy-update/uttar-pradesh-data-centre-policy-2026-powering-indias-ai-ready-digital-backbone/)
- Whalesbook — [Amazon Thane data centre faces scrutiny over water usage](https://www.whalesbook.com/news/English/other/Amazon-Thane-Data-Centre-Faces-Scrutiny-Over-Water-Usage/6a5e2f3dfe1c9287f4778dbb)
- Mangroves — [Maharashtra CRZ and mangrove buffer summary (1acre.in)](https://1acre.in/map-layers/maharashtra/maharashtra-crz); The Wire — [Maharashtra's data-centre race and its mangroves](https://m.thewire.in/article/environment/maharashtras-data-centre-race-is-headed-for-a-flood-driven-blackout-its-mangroves-hold-the-clue)
- Eco-sensitive zones — [SCC Online: Supreme Court modifies 1 km ESZ order (2023)](https://www.scconline.com/blog/post/2023/04/27/sc-modifies-order-on-eszs-within-one-km-radius-of-forests-sanctuaries-legal-research-legal-news-updates/); [Cyril Amarchand Mangaldas blog](https://corporate.cyrilamarchandblogs.com/2023/06/supreme-court-relaxes-directions-concerning-eco-sensitive-zones/)
- Power — [MSETCL "Final Cluster data" — indicative generator-injection capacity at RE cluster substations, not a substation list (PDF)](https://www.mahatransco.in/uploads/docs/MSETCL%20Final%20Cluster%20data_24.06.22%20(1).pdf); [STU plan 2024–34 (PDF)](https://www.mahatransco.in/uploads/docs/STU%20Plan%202024-25%20to%202033-24.pdf); Saur Energy — [Ambernath substation for data-centre park](https://www.saurenergy.com/solar-energy-news/maharashtra-approves-transmission-infrastructure-for-13-lakh-crore-data-centre-park-11902218); Invest India — [Green Open Access Rules 2022 explainer](https://www.investindia.gov.in/team-india-blogs/green-open-access-rules-2022-explainer); IEEFA — [Impact of the Green Energy Open Access Rules](https://ieefa.org/resources/impact-green-energy-open-access-rules-2022); [aakashx — data-centre site selection in India](https://www.aakashx.com/blog/data-center-site-selection-india/)
- Visakhapatnam — Google — [First AI hub in India, $15B](https://blog.google/intl/en-in/company-news/our-first-ai-hub-in-india-powered-by-a-15-billion-investment/); Google Cloud press — [Ground broken, April 2026](https://www.googlecloudpresscorner.com/2026-04-28-Google-Breaks-Ground-on-India-AI-Hub,-Launching-a-National-Industrial-Ecosystem-Alongside-Indias-Digital-Infrastructure-Milestone); TeamLease RegTech — [AP Data Center Policy 4.0](https://www.teamleaseregtech.com/updates/article/38147/andhra-pradesh-data-center-policy-40-2024-29/); Mongabay — [India bets on data centres](https://india.mongabay.com/2026/05/india-bets-on-data-centres-even-as-water-energy-use-concerns-mount/)
- EIA Notification 2006 — [Gazette PDF](https://environmentclearance.nic.in/writereaddata/EIA_notifications/2006_09_14_EIA.pdf)
- IMDA — [Call for Application – Data Centre 2](https://www.imda.gov.sg/proposal-submission/call-for-application-data-centre-2); EDB — [Four proposals selected in DC-CFA2](https://www.edb.gov.sg/en/about-edb/media-releases-publications/four-data-centre-proposals-selected-as-part-of-second-data-centre.html); DCD — [Singapore opens call for 200MW](https://www.datacenterdynamics.com/en/news/singapore-opens-call-to-develop-200mw-of-data-center-capacity/); Morgan Lewis — [Capacity allocation call](https://www.morganlewis.com/pubs/2026/03/singapore-announces-data-center-capacity-allocation-call)
- New Straits Times — [Johor enforces Singapore-level water efficiency](https://www.nst.com.my/news/regional/2026/01/1350723/johor-enforces-singapore-level-water-efficiency-data-centres); Bloomberg — [Malaysia's data center hub tightens approvals](https://www.bloomberg.com/news/articles/2025-11-26/malaysia-s-data-center-hub-tightens-approvals-on-water-worries); W.Media — [Johor stops approving Tier 1 and Tier 2](https://w.media/johor-stops-approving-tier-1-and-tier-2-data-centers-due-to-water-overuse/); The Diplomat — [Data centers and the right to water in Johor](https://thediplomat.com/2026/04/whose-water-powers-the-cloud-data-centers-and-the-right-to-water-in-johor/)
- JLL — [Japan's data centre market expands beyond Tokyo and Osaka](https://www.jll.com/en-in/insights/japan-s-data-centre-market-expands-beyond-tokyo-and-osaka); W.Media — [Hokkaido's power grid](https://w.media/data-center-boom-strains-hokkaidos-power-grid/); Japan Today — [Opposition grows in urban Japan](https://japantoday.com/category/tech/opposition-to-data-centres-grows-in-cramped-urban-japan)
- HRnetOne — [Data centre trends in Korea 2026](https://www.hrnetone.com/2026-deep-dive-data-center-development-trends-in-korea/); Cushman & Wakefield — [Data centres and the power challenge](https://www.cushmanwakefield.com/en/south-korea/insights/instant-insight-data-centre); Tech Times — [11 electricity zones](https://www.techtimes.com/articles/325742/20260827/south-korea-creates-11-electricity-zones-slash-ai-data-center-costs.htm)
- DCD — [Taiwan to stop large data centers in the north](https://www.datacenterdynamics.com/en/news/taiwan-to-stop-large-data-centers-in-the-north-cites-insufficient-power/); Reccessary — [5 MW rules](https://www.reccessary.com/en/news/Taiwan-data-centers-5MW-energy-efficiency); Taipei Times — [Taipower backs AI data centre plans](https://www.taipeitimes.com/News/biz/archives/2026/07/16/2003860797)
- Infrastructure NSW — [NSW Data Centre Guidelines, Aug 2026](https://www.infrastructure.nsw.gov.au/media/4jlictae/id0073_nsw-data-centre_guidelines.pdf); Smart Water Magazine — [Australia sets the rules](https://smartwatermagazine.com/news/smart-water-magazine/australia-sets-rules-what-new-data-centre-policies-mean-water-sector); AEMO — [Digital demand surge](https://www.aemo.com.au/newsroom/news-updates/digital-demand-surge); Climate Council — [Doing data centres right](https://www.climatecouncil.org.au/what-does-the-data-centre-boom-mean-for-australias-switch-to-renewables/)
