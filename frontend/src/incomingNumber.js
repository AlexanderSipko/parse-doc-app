// The proposed number is checked again on every save, including concurrent retries.
export async function saveWithIncomingNumber(document, submit, confirm) {
  let draft = document;
  while (true) {
    try {
      return { saved: await submit(draft), draft };
    } catch (error) {
      if (!error.suggestion) throw error;
      if (!confirm(error.message + '\n\nСохранить документ под номером «' + error.suggestion + '»?')) {
        return null;
      }
      draft = { ...draft, fields: draft.fields.map(field => field.key === 'incoming_number'
        ? { ...field, value: error.suggestion, status: 'corrected', verified: true } : field) };
    }
  }
}
