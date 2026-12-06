/** Build a CSV that spreadsheet applications cannot interpret as formulas. */
export function buildSafeCsv(headers: readonly string[], rows: ReadonlyArray<readonly unknown[]>): string {
  const serializeCell = (value: unknown): string => {
    const raw = value === null || value === undefined ? '' : String(value);
    // Excel and similar clients may ignore leading whitespace before treating
    // a cell as a formula. A quote forces textual interpretation.
    const text = /^[\u0000-\u0020]*[=+\-@]/.test(raw) ? `'${raw}` : raw;
    return `"${text.replace(/"/g, '""')}"`;
  };

  return '\uFEFF' + [headers, ...rows]
    .map((row) => row.map(serializeCell).join(','))
    .join('\r\n');
}

export function downloadCsv(content: string, filename: string): void {
  const blob = new Blob([content], { type: 'text/csv;charset=utf-8;' });
  const objectUrl = URL.createObjectURL(blob);
  const link = document.createElement('a');
  link.href = objectUrl;
  link.setAttribute('download', filename);
  document.body.appendChild(link);
  link.click();
  document.body.removeChild(link);
  URL.revokeObjectURL(objectUrl);
}
