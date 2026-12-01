/** The filename a Content-Disposition header names, or `fallback`. */
export const filenameFromDisposition = (disposition, fallback) =>
  (disposition || '').match(/filename="?([^";]+)"?/)?.[1] || fallback;

/** Hand a Blob to the browser as a file download. */
export const downloadBlob = (blob, filename) => {
  const url = window.URL.createObjectURL(blob);
  const link = document.createElement('a');
  link.href = url;
  link.setAttribute('download', filename);
  document.body.appendChild(link);
  link.click();
  link.remove();
  // Revoked after the browser has started the download, not before.
  setTimeout(() => window.URL.revokeObjectURL(url), 1000);
};
