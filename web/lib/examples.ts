/** Written by api/samples_formats/make_examples.py. What each one should lead to is in docs/examples.md, not here, so trying one is a fair test. */
export const EXAMPLES: { id: string; name: string; files: string[] }[] = [
  { id: "fernhill", name: "Fernhill, PDFs and Excel", files: ["Fernhill application.pdf", "Fernhill loss runs.pdf", "Fernhill property schedule.xlsx", "email from broker.txt"] },
  { id: "marina-way", name: "Marina Way, PDFs and Excel", files: ["MWMS application signed.pdf", "MWMS loss run.pdf", "MWMS values.xlsx", "covering email.txt"] },
  { id: "pellham", name: "Pellham Street, Word and PDFs", files: ["Pellham application.docx", "Pellham claims history.pdf", "Pellham values.pdf", "email.txt"] },
  { id: "harrow-creek", name: "Harrow Creek, scan and photo", files: ["scan0087.pdf", "IMG_5530.jpg", "harrow_values.csv", "email.txt"] },
  { id: "grandview", name: "Grandview, one saved email", files: ["Grandview Retail Centers.eml"] },
  { id: "gym", name: "A gym timetable", files: ["Gym timetable.pdf"] },
];

export const fetchExample = (id: string): Promise<File[]> => Promise.all(EXAMPLES.find((x) => x.id === id)!.files.map(async (name) => {
  const r = await fetch(`/examples/${id}/${encodeURIComponent(name)}`);
  // A sign-in page that has expired also answers, with HTML
  if (!r.ok || r.headers.get("content-type")?.startsWith("text/html")) throw new Error("The example didn’t load. Reload the page and try again.");
  return new File([await r.blob()], name);
}));
