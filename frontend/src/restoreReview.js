import { prepareReview } from './reviewSchema.js';

// Registry values are authoritative. OCR only restores pages and source locations.
export function restoreReview(document, personId, directFields, scan) {
  const draft = prepareReview({
    ...document, attempt_id: scan.attempt_id, direct_fields: directFields, document_id: document.id,
    person_id: personId, status: 'processed', pages: scan.pages,
    source_sha256: scan.source_sha256, layouts: scan.layouts ?? document.layouts,
    legacySource: !document.source_sha256, returned: true,
  });
  function evidence(field, source) {
    if (!source) return field;
    return {
      ...field, regions: source.regions, extracted_value: source.extracted_value,
      confidence: source.confidence, status: field.verified ? 'corrected' : source.status,
    };
  }
  draft.fields = draft.fields.map(field => evidence(field, scan.fields.find(f => f.key === field.key)));
  const available = [...scan.accounts];
  draft.accounts = draft.accounts.map(account => {
    const number = account.fields[0];
    const index = available.findIndex(a => a.fields[0]?.value === number.value);
    if (index < 0) return account;
    const [match] = available.splice(index, 1);
    return { ...account, fields: [evidence(number, match.fields[0])] };
  });
  return draft;
}
