export const LOCATIONS = [
  ["1", "2210 Harbor Point Rd, Savannah GA", "Cold storage", "MNC", "1998", "", "Y", 8400000, 3100000, 1500000],
  ["2", "415 Industrial Blvd, Macon GA", "Cold storage", "MNC", "2004", "2019", "Y", 5200000, 1900000, 800000],
  ["3", "88 Shop Rd, Columbia SC", "Cold storage", "JM", "1994", "", "Y", 4750000, 1650000, 700000],
  ["4", "1200 Donaldson Rd, Greenville SC", "Dry whse", "MNC", "2011", "2011", "Y", 3900000, 1400000, 600000],
  ["5", "6020 Rozzelles Ferry Rd, Charlotte NC", "Cold storage", "MNC", "2008", "2021", "Y", 4600000, 1750000, 750000],
  ["6", "3301 Amnicola Hwy, Chattanooga TN", "Dry whse", "NC", "2015", "2015", "Y", 2900000, 950000, 350000],
  ["7", "1744 Doug Barnard Pkwy, Augusta GA", "Truck terminal", "NC", "2016", "2016", "N", 2050000, 700000, 250000],
] as const;
export const total = (l: (typeof LOCATIONS)[number]) => l[7] + l[8] + l[9];
export const SOV_TOTAL = LOCATIONS.reduce((s, l) => s + total(l), 0);
export const FIRST_FIVE = LOCATIONS.slice(0, 5).reduce((s, l) => s + total(l), 0);

export const LOSSES = [
  { year: "2022", date: "11 Jul 2022", what: "Forklift damage to racking, Columbia", paid: 18400, reserved: 0, status: "Closed", premium: 188000 },
  { year: "2023", date: "02 Feb 2023", what: "Water damage, burst pipe, Charlotte", paid: 41750, reserved: 0, status: "Closed", premium: 196000 },
  { year: "2023", date: "19 Oct 2023", what: "Third-party injury, loading dock, Macon", paid: 22500, reserved: 0, status: "Closed", premium: 0 },
  { year: "2024", date: "08 Mar 2024", what: "Ammonia release, stock spoilage, Macon", paid: 287000, reserved: 125000, status: "Open", premium: 211000 },
  { year: "2025", date: "", what: "No losses reported", paid: 0, reserved: 0, status: "", premium: 229000 },
  { year: "2026", date: "30 Apr 2026", what: "Hail, roof units, Greenville", paid: 22900, reserved: 0, status: "Closed", premium: 242000 },
];
export const INCURRED = LOSSES.reduce((s, l) => s + l.paid + l.reserved, 0);
export const PREMIUM = LOSSES.reduce((s, l) => s + l.premium, 0);
