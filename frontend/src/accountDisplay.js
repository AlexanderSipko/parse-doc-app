export function groupedAccount(value) {
  return String(value ?? '').replace(/\s/g, '').replace(/(\d{4})(?=\d)/g, '$1 ');
}

// Translate the cursor through the unformatted value after an edit or paste.
export function accountEdit(text, cursor) {
  const value = text.replace(/\s/g, '');
  const prefix = text.slice(0, cursor).replace(/\s/g, '');
  return { value, caret: groupedAccount(prefix).length };
}
