// Courses shown on /notes, even before they have any notes.
// A course's notes go in web/content/notes/<slug>/.
export type Course = { slug: string; name: string };

export const COURSES: Course[] = [
  { slug: "international-economics", name: "International Economics" },
  { slug: "applied-microeconomics", name: "Applied Microeconomics" },
  { slug: "applied-statistics-2", name: "Applied Statistics 2" },
];

// A notes folder not in the list above still shows, under its folder name.
export const courseName = (slug: string) => COURSES.find((c) => c.slug === slug)?.name ?? slug;
