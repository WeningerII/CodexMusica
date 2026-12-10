/* exported listenHref, listenDestinations */
// Spotify indexes recordings by name. The longer demonstration query is specific to YouTube.
const listenHref = (name, instrument = false, service = 'YouTube') =>
  service === 'Spotify'
    ? 'https://open.spotify.com/search/' + encodeURIComponent(name)
    : 'https://www.youtube.com/results?search_query=' +
      encodeURIComponent(name + (instrument ? ' musical instrument solo demonstration' : ' music'));

function listenDestinations(name, instrument, esc) {
  return ['YouTube', 'Spotify']
    .map((service) => {
      const label = `Search ${service} for ${esc(name)} (opens in a new tab)`;
      const mark =
        service === 'Spotify'
          ? '<img class="cm-spotify-green" src="assets/services/spotify-green.svg" width="24" height="24" alt=""><img class="cm-spotify-white" src="assets/services/spotify-white.svg" width="24" height="24" alt="">'
          : '';
      return `<a class="cm-btn cm-btn-outline cm-listen-service" href="${listenHref(name, instrument, service)}" target="_blank" rel="noopener noreferrer" aria-label="${label}" title="${label}">${mark}${service}</a>`;
    })
    .join('');
}
