// Helpers for the list of columns ("fields") the user wants to extract.

export const MAX_FIELDS = 20;
export const MAX_FIELD_LENGTH = 80;

export const SUGGESTED_FIELDS = [
  'Title',
  'Price',
  'Rating',
  'Image',
  'Link',
  'Description',
  'Date',
  'Author',
  'Availability',
];

/** Split free text (newlines, commas or semicolons) into trimmed field names. */
export function parseFieldInput(text) {
  return String(text ?? '')
    .split(/[\n,;]+/)
    .map((part) => part.replace(/\s+/g, ' ').trim())
    .filter(Boolean);
}

/**
 * Append new names to an existing list, skipping case-insensitive duplicates,
 * over-long names and anything beyond MAX_FIELDS.
 * Returns { fields, rejected } where rejected lists names that were not added.
 */
export function addFields(existing, incoming) {
  const fields = [...existing];
  const seen = new Set(fields.map((f) => f.toLowerCase()));
  const rejected = [];
  for (const name of incoming) {
    const key = name.toLowerCase();
    if (seen.has(key)) continue;
    if (name.length > MAX_FIELD_LENGTH || fields.length >= MAX_FIELDS) {
      rejected.push(name);
      continue;
    }
    seen.add(key);
    fields.push(name);
  }
  return { fields, rejected };
}
