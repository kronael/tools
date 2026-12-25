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
| `static/htmx.min.js` | htmx 2, in the repository |

- ALWAYS keep htmx and its extensions in the repository. NEVER load them from a
  CDN: the page then depends on another host and the security policy must allow it.
- For a base style, ALWAYS set the variables of a classless sheet such as Pico to
  the app's roles. NEVER fight it with overrides per page.
- ALWAYS pass every value through the template's escaping, or through the
  language's escape function where strings build the page.

## One URL gives the page or its fragment

```html
<form id="filters" action="/" method="get"
      hx-get="/" hx-target="#rows" hx-swap="outerHTML" hx-push-url="true"
      hx-trigger="input delay:300ms, submit" hx-indicator="#rows">
  <label>Search <input type="search" name="q"></label>
  <noscript><button>Filter</button></noscript>
</form>
<p id="failed" role="status"></p>
<div id="rows" hx-get="/" hx-include="#filters" hx-trigger="every 300s"
     hx-swap="outerHTML" hx-indicator="#rows">…</div>
```

- ALWAYS answer `HX-Request: true` with the fragment and every other request with
  the whole page, from one handler and one query. ALWAYS send `Vary: HX-Request`.
- ALWAYS set `historyRestoreAsHxRequest` to `false` in the `htmx-config` meta tag,
  so that Back gets the whole page.
- The fragment is the whole `#rows` element with its `hx-` attributes, because
  `outerHTML` replaces it and the next poll needs them.
- ALWAYS put the filters in the URL. The form is a plain GET form, so it works
  without a script and a reload keeps the list.
- A list that must stay current polls itself and sends the filters with it.
  Server-sent events are for messages that the user waits for.

## Loading and failure

- While a request runs, ALWAYS keep the old rows and dim them:
  `#rows.htmx-request { opacity: .55 }`. NEVER swap in a blank or a skeleton.
- htmx does not swap a 4xx or 5xx answer, so a failed refresh looks like fresh
  data. ALWAYS listen for `htmx:responseError` and `htmx:sendError`, write the
  failure and the age of the rows into `#failed`, and clear it on success.
- For a form error, ALWAYS answer 422 with the form and its messages, and allow
  422 to swap in `responseHandling`.

## Theme and charts

- A page without a theme control needs only `color-scheme` and a
  `prefers-color-scheme` block. With a control, ALWAYS load a small blocking
  script in `head` that sets the saved theme before the first paint.
- ALWAYS draw a chart as inline SVG on the server. A short script may read the
  points from a `data-` attribute to show one value, by pointer and arrow keys.

## Tests

- ALWAYS request each page twice in a test, with and without `HX-Request`, and
  check that both hold the same rows. ALWAYS check that each `hx-target` exists
  on the whole page.
- One browser test covers filter, Back, reload and a failed refresh.

[Response handling](https://htmx.org/docs/#response-handling) ·
[Caching and history](https://htmx.org/docs/#caching) ·
[Server-sent events](https://htmx.org/extensions/sse/) ·
[Pico variables](https://picocss.com/docs/css-variables)
