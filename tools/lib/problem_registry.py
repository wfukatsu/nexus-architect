"""Read the documented problem type URI table and the earlier numbered slug table."""
import re


def statuses(text):
    """Return the HTTP status codes allowed for each registered problem slug."""
    result = {}
    for line in text.splitlines():
        row = line.strip()
        if not row.startswith("|"):
            continue
        cells = [cell.strip() for cell in row.split("|")[1:-1]]
        numbered = bool(cells and cells[0].isdigit())
        if numbered:
            cells = cells[1:]
        if len(cells) < 3:
            continue
        kind, _, codes = cells[:3]
        if kind.startswith("`") and kind.endswith("`"):
            kind = kind[1:-1]
        if codes.startswith("`") and codes.endswith("`"):
            codes = codes[1:-1]
        uri = re.fullmatch(r"https://[^/\s`]+/problems/([a-z0-9-]+)", kind)
        if uri:
            slug = uri[1]
        elif numbered and re.fullmatch(r"[a-z0-9-]+", kind):
            slug = kind
        else:
            continue
        if re.fullmatch(r"[1-5][0-9]{2}(?:[ /]+[1-5][0-9]{2})*", codes):
            result[slug] = {int(code) for code in re.findall(r"[0-9]{3}", codes)}
    return result
