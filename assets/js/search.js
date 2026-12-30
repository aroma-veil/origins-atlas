// Every word in the query must appear in the origin's flattened text.
window.matchesSearch = function (record, query) {
  return query.toLowerCase().split(/\s+/).filter(Boolean).every(word => record.text.includes(word));
};
