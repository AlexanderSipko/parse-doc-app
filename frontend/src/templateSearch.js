const alphabet = new Intl.Collator('ru', { sensitivity: 'base', numeric: true });
const normalize = text => text.toLocaleLowerCase('ru').replaceAll('ё', 'е');

export function matchingTemplates(options, query) {
  const words = normalize(query).trim().split(/\s+/);
  return options.filter(([, label]) => {
    const title = normalize(label);
    return words.every(word => title.includes(word));
  }).sort((a, b) => alphabet.compare(a[1], b[1]));
}
