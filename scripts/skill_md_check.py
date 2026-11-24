#!/usr/bin/env python3
"""skill_md_check.py [SKILL_DIR]: is SKILL.md a skill a harness will take? (the same file in the three skills)

Checks the front matter of SKILL.md by the rules of the Agent Skills format (the rules of the official
quick_validate.py of skill-creator): the file begins with a `---` block; only the keys name, description,
license, allowed-tools, metadata, compatibility; name = lower-case letters, digits and single hyphens, at most
64 characters, equal to the directory name; description = text without angle brackets, at most 1024 characters
(a longer one is refused by an upload and cut by a harness: the trigger words at its end are lost);
compatibility at most 500 characters. The long text belongs in the body of SKILL.md, not in the description.

Needs nothing but python 3 (no config file, no broker, no library). Where PyYAML is installed its reading of
the block is compared with this file's own reading. Prints one PASS/FAIL line per rule and a RESULT line;
exit code 0 = PASS, 1 = FAIL. SKILL_DIR defaults to the skill this file is shipped in."""
import os, re, sys

NAME_MAX, DESC_MAX, COMPAT_MAX = 64, 1024, 500
ALLOWED = ("name", "description", "license", "allowed-tools", "metadata", "compatibility")

class Bad(Exception):
    pass

def front_matter(text):
    """The text between the first two `---` lines, or Bad."""
    if not text.startswith("---\n"):
        raise Bad("SKILL.md does not begin with a `---` line (no front matter)")
    end = text.find("\n---", 4)
    if end < 0 or text[end + 4:end + 5] not in ("\n", ""):
        raise Bad("the front matter of SKILL.md has no closing `---` line")
    return text[4:end]

def parse(block):
    """The top-level keys of a front matter block, read without any library. Understood: `key: text`,
    `key: "text"`, `key: 'text'`, `key: >` / `key: |` (with - or +) followed by indented lines, and a key whose
    value is an indented mapping or list (kept as its raw text). Anything else is Bad."""
    out, lines, i = {}, block.split("\n"), 0
    while i < len(lines):
        ln = lines[i]
        i += 1
        if not ln.strip() or ln.lstrip().startswith("#"):
            continue
        m = re.match(r"^([A-Za-z0-9_-]+):(?:[ \t]+(.*))?$", ln)
        if not m:
            raise Bad("front matter line %d is not `key: value`: %r" % (i, ln[:60]))
        key, val = m.group(1), (m.group(2) or "").strip()
        if key in out:
            raise Bad("front matter key %s is there twice" % key)
        body = []
        while i < len(lines) and (not lines[i].strip() or lines[i][:1] in (" ", "\t")):
            body.append(lines[i])
            i += 1
        more = i < len(lines) or (bool(body) and not body[-1].strip())   # the block's last line ends with a line break
        while body and not body[-1].strip():
            body.pop()
        if val[:1] in (">", "|") and re.match(r"^[>|][+-]?$", val):
            ind = min((len(b) - len(b.lstrip(" ")) for b in body if b.strip()), default=0)
            rows = [b[ind:] if b.strip() else "" for b in body]
            if val[0] == "|":
                text = "\n".join(rows)
            else:                                        # folded: a line break is a space, an empty line a break
                text, prev = "", None
                for r in rows:
                    if prev is None:
                        text = r
                    elif r == "":
                        text += "\n"
                    elif prev == "" or text.endswith("\n"):
                        text += r
                    else:
                        text += " " + r
                    prev = r
            out[key] = text + ("\n" if rows and more and not val.endswith("-") else "")
        elif body:
            if val:
                raise Bad("front matter key %s: a value that goes on over more lines must be a `>` or `|` block" % key)
            out[key] = {"raw": "\n".join(body)}          # a mapping or a list (metadata, allowed-tools): not text
        elif len(val) >= 2 and val[0] == val[-1] and val[0] in "\"'":
            out[key] = val[1:-1]
        elif val[:1] in ("[", "{"):
            out[key] = {"raw": val}
        else:
            out[key] = re.sub(r"\s+#.*$", "", val)
    return out

def check(skill_dir):
    """[(ok, text)] for the SKILL.md of skill_dir."""
    res = []
    path = os.path.join(skill_dir, "SKILL.md")
    if not os.path.isfile(path):
        return [(False, "no SKILL.md in %s" % skill_dir)]
    try:
        text = open(path, encoding="utf-8").read()
        fm = parse(front_matter(text))
    except (Bad, UnicodeDecodeError) as e:
        return [(False, str(e))]
    res.append((True, "SKILL.md begins with a front matter block that can be read"))
    extra = sorted(k for k in fm if k not in ALLOWED)
    res.append((not extra, "only the keys of the skill format (%s)" % ", ".join(ALLOWED) if not extra else
                "front matter key(s) the skill format does not know: %s" % ", ".join(extra)))
    name, desc = fm.get("name"), fm.get("description")
    if not isinstance(name, str) or not name.strip():
        res.append((False, "the front matter has no name"))
    else:
        name = name.strip()
        good = bool(re.match(r"^[a-z0-9]+(-[a-z0-9]+)*$", name))
        res.append((good, "name %s: lower-case letters, digits and single hyphens" % name if good else
                    "name %r must be lower-case letters, digits and single hyphens (not at an end, not doubled)" % name[:80]))
        res.append((len(name) <= NAME_MAX, "name is %d characters (at most %d)" % (len(name), NAME_MAX)))
        here = os.path.basename(os.path.abspath(skill_dir))
        res.append((name == here, "name equals the directory name" if name == here else
                    "name %s is not the directory name %s" % (name, here)))
    if not isinstance(desc, str) or not desc.strip():
        res.append((False, "the front matter has no description (text)"))
    else:
        desc = desc.strip()                              # as a harness counts it: without the line break of a block's end
        angle = "<" in desc or ">" in desc
        res.append((not angle, "description has no angle brackets" if not angle else
                    "description holds an angle bracket (< or >): the skill format refuses it"))
        n = len(desc)
        res.append((n <= DESC_MAX, "description is %d characters (at most %d)" % (n, DESC_MAX) if n <= DESC_MAX else
                    "description is %d characters, the skill format allows %d: cut it, the detail belongs in the body" % (n, DESC_MAX)))
    comp = fm.get("compatibility")
    if comp is not None:
        good = isinstance(comp, str) and len(comp) <= COMPAT_MAX
        res.append((good, "compatibility is text of at most %d characters" % COMPAT_MAX))
    try:
        import yaml
    except ImportError:
        yaml = None
    if yaml is None:                                     # always the same number of lines, with or without the library
        res.append((True, "PyYAML is not installed here: not compared (this check's own reading stands)"))
    else:                                                # the reading a harness has: must be the same text
        try:
            y = yaml.safe_load(front_matter(text))
            same = isinstance(y, dict) and all(y.get(k) == fm.get(k) for k in ("name", "description") if isinstance(fm.get(k), str)) \
                and sorted(y) == sorted(fm)
            res.append((same, "PyYAML reads the same name and description" if same else
                        "PyYAML reads another name or description than this check: write them as plain `key: text` or a `>` block"))
        except yaml.YAMLError as e:
            res.append((False, "PyYAML cannot read the front matter: %s" % str(e).split("\n")[0][:100]))
    return res

def main():
    if len(sys.argv) > 2 or (len(sys.argv) == 2 and sys.argv[1] in ("-h", "--help")):
        print(__doc__)
        sys.exit(0 if len(sys.argv) == 2 else 1)
    d = sys.argv[1] if len(sys.argv) == 2 else os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")
    res = check(d)
    for ok, text in res:
        print("%s: %s" % ("PASS" if ok else "FAIL", text), flush=True)
    good = all(ok for ok, _ in res)
    print("RESULT: %s (SKILL.md front matter, %d of %d rules)" % ("PASS" if good else "FAIL", sum(1 for ok, _ in res if ok), len(res)))
    sys.exit(0 if good else 1)

if __name__ == "__main__":
    main()
