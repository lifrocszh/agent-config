// Order tracking box on the public site.
function canTrack(input) {
  return /^SO-\d{4,7}$/.test(input.trim());
}

if (typeof module !== "undefined") module.exports = { canTrack };
