# Agent notes

**Were you asked to use, recommend, or install skills from here?** Follow [INSTALL.md](INSTALL.md)
and ignore the rest of this file.

**Are you changing this repository?** Read [CONTRIBUTING.md](CONTRIBUTING.md) first.

- Each root folder with a `SKILL.md` is one skill. Write in English.
- Do not edit generated files: `CATALOG.md`, the marked README blocks, `assets/shelf-*.svg`,
  the area entries in `.claude-plugin/marketplace.json`, and `plugins/caio-frontend/skills`.
  Change the source, then run the builder with `--apply`.
- A new skill also needs an entry in `setup/catalog-groups.json`.
- Installer code uses only the Python 3.9 standard library. Test it with `--home` and a
  temporary folder, never with the real home.
- Folders ignored by git are private. Never mention them in a tracked file.

Run before you finish:

```sh
python3 -B setup/doctor.py --strict
python3 -B setup/build_catalog.py
python3 -B setup/build_readme.py
python3 -B setup/build_frontend.py
python3 -B -m unittest discover -s setup/tests
```
