# OSC 508 specification

[`osc508.md`](osc508.md) is the canonical specification of OSC 508, a draft protocol that lets terminal programs send an accessibility tree to the terminal. The HTML version is at [osc508.github.io/spec](https://osc508.github.io/spec/).

## Updating the spec

Edit `osc508.md` and commit it, then run:

```
./publish.sh
git push origin main gh-pages
```

`publish.sh` renders the page and commits it to the `gh-pages` branch, which GitHub Pages serves. It needs Node and nothing else. It stops if a link or a `§` reference points to a section that doesn't exist.

To render without committing, run `node build.mjs`, which writes to `dist/`.

The page uses the stylesheet and icons of the [website](https://github.com/osc508/osc508.github.io), which is served from the same origin. The header is a copy of the website's, so change both together.
