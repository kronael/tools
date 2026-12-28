# Setup — an app of server-rendered pages

Use it for a new app whose pages read and change server data. One process
serves the pages, there is no build step, and each page works without a script.
The `ui` skill owns what the pages show.

## Files

| File | Holds |
|---|---|
| `layout` | the document around a page, the navigation, number and date formats, the one table of signs |
| one handler per page | parses the query, loads the data, renders the page or its fragment |
| `static/site.css` | the colour, type and spacing roles in `:root`, then the elements |
| `static/icons.svg` | one sprite, used as `<svg><use href="/static/icons.svg#i-name"/></svg>` |
| `static/htmx.min.js` | htmx 2 and its extensions |

- For a base style, ALWAYS set the variables of a classless sheet such as Pico to
  the app's roles. NEVER fight it with overrides per page.
- ALWAYS pass every value through the template's escaping, or through the
  language's escape function where strings build the page.

## One URL gives the page or its fragment

```html
<meta name="htmx-config" content='{"historyCacheSize": 0, "refreshOnHistoryMiss": true}'>

<form id="filters" action="/" method="get"
      hx-get="/" hx-target="#rows" hx-swap="outerHTML" hx-push-url="true"
      hx-trigger="input delay:300ms, submit" hx-indicator="#rows">
  <label>Search <input type="search" name="q" value="{{ q }}"></label>
  <noscript><button>Filter</button></noscript>
</form>
<p id="failed" role="status"></p>
<div id="rows" hx-get="/" hx-include="#filters" hx-trigger="every 300s"
     hx-swap="outerHTML" hx-replace-url="true" hx-sync="#filters:abort" hx-indicator="#rows">…</div>
```

- ALWAYS render both answers from one handler and one query, and send
  `Vary: HX-Request`.
- ALWAYS turn the history cache off, as the meta tag does, so that Back loads the
  whole page. The cache restores the rows but not the typed filter, and the next
  poll then replaces the filtered rows with all rows.
- ALWAYS render each filter with its current value.
- The fragment is the whole `#rows` element with its `hx-` attributes, because
  `outerHTML` replaces it and the next poll needs them.
- The form is a plain GET form, so it works without a script.
- A list that must stay current polls itself and sends the filters with it.
  `hx-sync` drops a poll that meets a filter request, so that the older answer
  cannot replace the newer one. `hx-replace-url` keeps the address equal to the rows
  after a filter request that failed.
  Server-sent events are for messages that the user waits for.

## Loading and failure

- While a request runs, ALWAYS keep the old rows readable and show a thin line
  above them, drawn by `#rows.htmx-request::before`. NEVER dim the text, swap in a
  blank or show a skeleton.
- htmx does not swap a 4xx or 5xx answer, so a failed refresh looks like fresh
  data. ALWAYS listen for `htmx:responseError` and `htmx:sendError`, write the
  failure and the age of the rows into `#failed`, and clear it on success.
- For a form error, ALWAYS answer 422 with the form and its messages, and allow
  422 to swap in `responseHandling`.

## Charts

- ALWAYS draw a chart as inline SVG on the server. A short script may read the
  points from a `data-` attribute to show one value, by pointer and arrow keys.

## Tests

- ALWAYS request each page twice in a test, with and without `HX-Request`, and
  check that both hold the same rows. ALWAYS check that each `hx-target` exists
  on the whole page.
- One browser test covers two filters in a row, Back, the next poll, a reload and a
  failed refresh.

[Response handling](https://htmx.org/docs/#response-handling) ·
[Caching and history](https://htmx.org/docs/#caching) ·
[Server-sent events](https://htmx.org/extensions/sse/) ·
[Pico variables](https://picocss.com/docs/css-variables)
