// What a person should look at in each stage's output, for the stage's "i" and the "Your part" box on the Build
// screen. Stages marked `you` need a person: the build stops there, or a person writes the file.

export interface StageGuide {
  check: string;
  you?: boolean;
}

export const STAGE_GUIDE: Record<string, StageGuide> = {
  s00: {
    you: true,
    check:
      "The region's name, country and bounding box. The map opens where the camera points, and any pin outside the box is refused, so a box that is too small hides real parcels.",
  },
  s01: {
    check:
      "The sources the scout proposed: each should be an official source it actually fetched (regulator, transmission utility, water authority). Anything missing or doubtful goes into the recipe before you approve it.",
  },
  cpA: {
    you: true,
    check:
      "Read the recipe end to end: the OpenStreetMap extract, the boundary relation, the protected-area tags and the Earth Engine datasets. Edit it here if something is wrong, then approve. Nothing is downloaded until you do.",
  },
  s02: {
    check:
      "Compare the outline's area and district count with the official figures in the facts. A large gap means the wrong boundary relation or an outline that did not close.",
  },
  s03: {
    check: "Every global dataset should return values across the whole outline. A gap means some parcels will be missing that fact.",
  },
  s04: {
    check:
      "How many parks and sanctuaries were found, and whether the ones you know are there. The shapes are volunteer-mapped: screening grade, to verify with the forest department.",
  },
  s05: {
    check: "Zone shapes are used as mapped and may follow a draft notification. Note any zone you know of that is missing.",
  },
  s06: {
    check:
      "The count of 220 kV and higher substations, and how many have no voltage tag. Untagged substations are not counted, so grid distances may be overstated where tagging is poor.",
  },
  s07: {
    check:
      "What the collector found per corpus, district and language. Nothing it found is used until a person approves it at checkpoint B, so check coverage here: empty cells become searches for the next build.",
  },
  s08: {
    check:
      "The parcel count and size spread, and that named company projects were removed. Very few parcels means industrial land is sparsely mapped here.",
  },
  s09a: {
    check:
      "Earth Engine's time used and any failed batches. Every parcel should come out with water stress, flood history, land cover and heat, today and in 2050.",
  },
  s09b: {
    check: "Join counts: parcels inside protected areas or zones, distances to substations. A zero where you expect hits is worth a look.",
  },
  s10: {
    check: "The hexagon count per layer. Each layer is shown alone on the siting map; none is a combined score.",
  },
  s11: {
    you: true,
    check:
      "The hard rules and the water-use assumptions, each citing its legal or technical source. A new region starts from a template not yet reviewed for this jurisdiction: edit it here.",
  },
  s12: {
    check:
      "Every blocking check must pass, and the known-answer tests compare points whose answer you already know. REVIEW.md is the checklist you sign next.",
  },
  cpB: {
    you: true,
    check:
      "Read REVIEW.md, tick the documents that may enter search, and check the rules and assumptions (edit them here if needed). Then approve; publishing refuses without it.",
  },
  s13: {
    check:
      "The new version number and the documents sent to search. A pack built from the admin view stays a labelled draft until the team reviews it.",
  },
};

// States and provinces for the new-region form: JAPAC countries whose first-level divisions are the ones the
// boundary lookup reads. Any other place can be typed.
export const PLACES: Record<string, string[]> = {
  Australia: [
    "Australian Capital Territory", "New South Wales", "Northern Territory", "Queensland", "South Australia", "Tasmania",
    "Victoria", "Western Australia",
  ],
  Bangladesh: ["Barishal", "Chattogram", "Dhaka", "Khulna", "Mymensingh", "Rajshahi", "Rangpur", "Sylhet"],
  India: [
    "Andaman and Nicobar Islands", "Andhra Pradesh", "Arunachal Pradesh", "Assam", "Bihar", "Chandigarh", "Chhattisgarh",
    "Dadra and Nagar Haveli and Daman and Diu", "Delhi", "Goa", "Gujarat", "Haryana", "Himachal Pradesh", "Jammu and Kashmir",
    "Jharkhand", "Karnataka", "Kerala", "Ladakh", "Lakshadweep", "Madhya Pradesh", "Maharashtra", "Manipur", "Meghalaya",
    "Mizoram", "Nagaland", "Odisha", "Puducherry", "Punjab", "Rajasthan", "Sikkim", "Tamil Nadu", "Telangana", "Tripura",
    "Uttar Pradesh", "Uttarakhand", "West Bengal",
  ],
  Indonesia: [
    "Aceh", "Bali", "Bangka Belitung Islands", "Banten", "Bengkulu", "Central Java", "Central Kalimantan", "Central Papua",
    "Central Sulawesi", "East Java", "East Kalimantan", "East Nusa Tenggara", "Gorontalo", "Highland Papua", "Jakarta", "Jambi",
    "Lampung", "Maluku", "North Kalimantan", "North Maluku", "North Sulawesi", "North Sumatra", "Papua", "Riau", "Riau Islands",
    "South Kalimantan", "South Papua", "South Sulawesi", "South Sumatra", "Southeast Sulawesi", "Southwest Papua", "West Java",
    "West Kalimantan", "West Nusa Tenggara", "West Papua", "West Sulawesi", "West Sumatra", "Yogyakarta",
  ],
  Japan: [
    "Aichi", "Akita", "Aomori", "Chiba", "Ehime", "Fukui", "Fukuoka", "Fukushima", "Gifu", "Gunma", "Hiroshima", "Hokkaido",
    "Hyogo", "Ibaraki", "Ishikawa", "Iwate", "Kagawa", "Kagoshima", "Kanagawa", "Kochi", "Kumamoto", "Kyoto", "Mie", "Miyagi",
    "Miyazaki", "Nagano", "Nagasaki", "Nara", "Niigata", "Oita", "Okayama", "Okinawa", "Osaka", "Saga", "Saitama", "Shiga",
    "Shimane", "Shizuoka", "Tochigi", "Tokushima", "Tokyo", "Tottori", "Toyama", "Wakayama", "Yamagata", "Yamaguchi",
    "Yamanashi",
  ],
  Malaysia: [
    "Johor", "Kedah", "Kelantan", "Kuala Lumpur", "Labuan", "Malacca", "Negeri Sembilan", "Pahang", "Penang", "Perak", "Perlis",
    "Putrajaya", "Sabah", "Sarawak", "Selangor", "Terengganu",
  ],
  "New Zealand": [
    "Auckland", "Bay of Plenty", "Canterbury", "Gisborne", "Hawke's Bay", "Manawatū-Whanganui", "Marlborough", "Nelson",
    "Northland", "Otago", "Southland", "Taranaki", "Tasman", "Waikato", "Wellington", "West Coast",
  ],
  "South Korea": [
    "Busan", "Daegu", "Daejeon", "Gangwon", "Gwangju", "Gyeonggi", "Incheon", "Jeju", "North Chungcheong", "North Gyeongsang",
    "North Jeolla", "Sejong", "Seoul", "South Chungcheong", "South Gyeongsang", "South Jeolla", "Ulsan",
  ],
  "Sri Lanka": ["Central", "Eastern", "North Central", "North Western", "Northern", "Sabaragamuwa", "Southern", "Uva", "Western"],
};

export const OTHER = "Another place…";
