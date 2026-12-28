"""Regenerate the fictional survey files and their independent row key."""
from pathlib import Path
import json

SITES = ["North intake", "Lower farm drain", "Ford", "Mill weir", "Hospital outfall",
         "Orchard bend", "Wetland east", "Wetland west", "Quarry sump", "Reservoir",
         "School jetty", "Old bridge", "Rail crossing", "Canal lock", "South intake",
         "Quay", "Spillway", "Estuary"]
SEASONS = ("March baseline", "June low flow", "September storm", "December thaw")


def tables():
    yield "Station register", ["Station", "Reach", "Bank", "Access"], [
        [f"R{i:02}", site, "LR"[i % 2], r"gate A \| B" if i == 3 else "permit" if i % 4 else ""]
        for i, site in enumerate(SITES, 1)]
    yield "Meter calibration before deployment", ["Meter", "Buffer pH", "Observed", "Slope (%)", "Flag"], [
        [f"PH-{i//3+1}", str([4, 7, 10][i%3]), f"{[4, 7, 10][i%3]+(i%5-2)/100:.2f}",
         f"{98+i%4/3:.1f}", "repeat" if i == 8 else ""] for i in range(12)]
    for season, title in enumerate(SEASONS):
        yield title + " — surface water", [
            "Station", "Reach", "pH", "T (°C)", "EC (µS/cm)", "O₂ (mg/L)",
            "NO₃ (mg/L)", "Turbidity (NTU)", "Flag"], [
            [f"R{i:02}", site, f"{7+(i%6)/10:.2f}", f"{[9,19,14,4][season]+i/10:.1f}",
             str(365+3*i+season), f"{10-i/10-season/5:.1f}",
             "<0.05" if i%4==0 else f"{(i%7+1)*.12:.2f}",
             f"{(i%5+1)*[1.2,.7,6.1,1.3][season]:.1f}", "†" if i==8 else ""]
            for i, site in enumerate(SITES, 1)]
    yield "Trip blanks", ["Bottle", "Cu (µg/L)", "Zn (µg/L)"], [
        [f"TB-{i:02}", "<0.2", "<1" if i != 5 else "1.1"] for i in range(1,11)]
    yield "Paired field duplicates", ["Station", "Sample", "Cu (µg/L)", "Zn (µg/L)", "RPD (%)", "Disposition"], [
        [f"R{1+i//2:02}", "AB"[i%2], f"{1+i//2*.1:.1f}", str(8+i%2),
         "11.8", "retain"] for i in range(30)]
    yield "Reporting limits by method", ["Analyte", "Method", "Unit", "LOD", "LOQ", "Batch", "Note"], [
        [element, "ICP-MS", "µg/L", f"{limit:.2f}", f"{limit*3:.2f}", "24-B",
         "matrix spike" if i==3 else ""]
        for i,(element,limit) in enumerate(zip("Cu Zn Fe Mn Ni As Pb Cd Cr Se".split(),
                                               [.2,1,2,.1,.2,.1,.05,.01,.3,.2]))]
    yield "Sediment extracts — dry mass", ["Station", "Cu (mg/kg)", "Zn (mg/kg)", "Qualifier"], [
        [f"R{i:02}", f"{3+i*.2:.1f}", str(32+i), "retest" if i == 7 else ""]
        for i in range(1,13)]


def reading(side):
    """Return original Markdown and an external physical-line answer key."""
    lines = ["# Alder catchment | annual monitoring return", "",
             "Grab samples were collected upstream of each access point. Blanks travelled with the coolers.",
             "Results below the reporting limit retain the less-than sign.", ""]
    key = {}
    sections = list(enumerate(tables(), 1))
    if side == "B":
        sections[2], sections[4] = sections[4], sections[2]
    for n, (title, header, rows) in sections:
        if n == 3:
            lines.extend(["## Seasonal profiles", "",
                          "Conductivity was corrected to 25 °C. Stations were visited in register order.",
                          "Where access changed, crews recorded the nearest safe sampling point.", ""])
        if n == 7:
            lines.extend(["## Quality control", "",
                          "Trip blanks accompanied each shipment. The field duplicates below share station codes with the survey.",
                          "Results are reported in µg/L unless a table specifies dry mass.", ""])
        caption = f"Table {n}. {title}"
        late = side == "C" and n == 4
        if not late:
            lines.extend([caption, ""])
        def row(cells):
            if side == "D" and n == 9:
                cells = [cells[i] for i in (0, 1, 2, 4, 3, 5, 6)]
            return "| " + " | ".join(cells) + " |"
        prose = side == "D" and n == 7
        if not prose:
            lines += [row(header), row(["---"]*len(header))]
        items = list(enumerate(rows))
        if side == "C":
            items[2:5] = reversed(items[2:5])
        for i, cells in items:
            if side == "B" and i == 6 and n in (3, 6, 8):
                continue
            if side == "C" and n == 8 and i == 15:
                lines += ["", "Alder catchment — page 14", "", row(header), row(["---"]*len(header))]
            if side == "D" and n == 5 and i == 5:
                lines.append("")
            if n in (3, 5) and i in (0,1,2,3) and side == "B":
                # OCR dropped the first four values into the wrong seasonal block.
                cells = list(tables())[2 if n == 5 else 4][2][i]
            value = row(cells) if not prose else f"{cells[0]} contained Cu {cells[1]} and Zn {cells[2]} µg/L."
            if side == "B":
                value = value.replace("R01", "RO1").replace("<0.05", "<O.05")
            if side == "C":
                value = value.replace("Wetland", "WetIand").replace(" |  |", " |")
            if side == "D":
                value = value.replace("Hospital outfall", "Hospital\noutfall").replace("7.10", "7,10")
            for part in value.splitlines():
                lines.append(part)
                key[len(lines)] = (n, i)
        lines.append("")
        if late:
            lines.extend([caption, ""])
        if 3 <= n <= 6:
            lines.extend(["† Access restricted. Sample collected from the downstream footpath.", ""])
    return "\n".join(lines), key


if __name__ == "__main__":
    root = Path(__file__).parent
    keys = {}
    for side in "ABCD":
        text, keys[side] = reading(side)
        (root / f"{side}.md").write_bytes(text.encode())
    (root / "rows.json").write_text(json.dumps(keys, separators=(",", ":")) + "\n", encoding="utf-8")
