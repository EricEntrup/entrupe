# entrupe

Commercial homepage for the entrupe conversational portfolio service. This is a lightweight HTML/CSS prototype based on the approved minimalist white, charcoal, and teal design.

## Preview

From this directory, run:

```sh
python3 -m http.server 8000
```

Open http://localhost:8000.

## Integrating the actual local application

- Serve the commercial homepage at `/`.
- Move or mount the existing candidate experience at `/eric/`, preserving its backend, API routes, evidence rendering, and chat behavior.
- All portfolio links on the homepage use the relative `./eric/` route.
- The included `eric/index.html` is a **temporary redirect** to the previously published Ask Eric Entrup site. Replace it with the actual candidate route during integration.
- Add a discreet "Powered by entrupe." link on the existing candidate page that returns to `/`.
- The creation buttons explain that onboarding is not implemented. Connect them to a real creation route when available.

This repository currently contains only the commercial frontend and the temporary redirect. It does not include, replace, or modify the local AI agent, its backend, or credentials. The displayed conversation is illustrative, not an actual model response.

If your local project has its own Git history, integrate these files explicitly instead of force-pushing or overwriting existing work.
