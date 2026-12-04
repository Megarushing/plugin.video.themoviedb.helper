from tmdbhelper.lib.addon.plugin import get_setting, get_localized
from tmdbhelper.lib.addon.stablerandom import stable_random
from tmdbhelper.lib.items.directories.tmdb.lists_related import ListRecommendations
from tmdbhelper.lib.items.directories.sync.lists_standard import ListMostWatched, ListHistory


class ListRandomBecauseYouWatched(ListRecommendations):
    def get_items(self, info, tmdb_type, **kwargs):

        func = ListMostWatched if info in ('sync_becausemostwatched', 'trakt_becausemostwatched') else ListHistory

        watched_items = func(-1, self.paramstring)
        watched_items.list_properties.next_page = False
        watched_items = watched_items.get_items(tmdb_type=tmdb_type)

        if not watched_items:
            return

        limit = get_setting('trakt_becausewatchedseed', 'int') or 5
        watched_items = watched_items[:limit]

        # Same daily pick as before; if that title has NO TMDb recommendations (e.g. O.J.: Made in America),
        # try the other recent titles in a stable daily order instead of leaving the row empty all day.
        rng = stable_random(self.paramstring)
        first = rng.choice(watched_items)
        rest = [i for i in watched_items if i is not first]
        rng.shuffle(rest)

        localized = get_localized(32288)
        items = None
        for item in [first] + rest:
            try:
                label = item['label']
                tmdb_type = item['params']['tmdb_type']
                tmdb_id = item['params']['tmdb_id']
            except (AttributeError, KeyError, TypeError):
                continue
            params = {
                'info': 'recommendations',
                'tmdb_type': tmdb_type,
                'tmdb_id': tmdb_id,
            }
            if item is not first:
                # list_properties caches the request url (first title's id): reset it for this title
                self.__dict__.pop('list_properties', None)
            items = super().get_items(**params)
            if items:
                break
        if not items:
            return

        self.plugin_category = f'{localized} {label}'
        self.property_params.update(
            {
                'widget.label': label,
                'widget.tmdb_type': tmdb_type,
                'widget.tmdb_id': tmdb_id,
                'widget.category': localized,
            }
        )

        return items
