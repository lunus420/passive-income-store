import json
import os
import re

# Adjective prefixes added by ai_enhancer.enhance_deal() — stripped when
# normalising titles so an override still matches after re-enhancement
# (the adjective is random per run, as is the deal id).
ADJECTIVE_PREFIXES = [
    "epic", "insane", "unbeatable", "must-have", "viral", "premium",
    "exclusive", "savage", "brutal", "elite", "legendary", "extreme",
]


def normalize_title(title):
    """Lowercase, strip the enhancer's adjective prefix and punctuation, and
    collapse whitespace — so the same deal matches across daily re-runs even
    though its id and adjective change every run."""
    t = (title or "").lower().strip()
    for adj in ADJECTIVE_PREFIXES:
        if t.startswith(adj + ":"):
            t = t[len(adj) + 1:].strip()
            break
    t = re.sub(r"[^a-z0-9]+", " ", t)
    return re.sub(r"\s+", " ", t).strip()


def load_overrides(automation_dir):
    """Load automation/image_overrides.json if present. Returns
    (by_link, by_title) dicts; empty dicts when the file is missing or
    invalid, so a bad override file can never break the daily run."""
    path = os.path.join(automation_dir, "image_overrides.json")
    try:
        with open(path, "r") as f:
            data = json.load(f)
        return data.get("by_link", {}) or {}, data.get("by_title", {}) or {}
    except Exception as e:
        print(f"Note: image overrides not applied ({e}).")
        return {}, {}


def apply_image_overrides(deals, by_link, by_title):
    """Apply verified image overrides to every merged deal. Matching is by
    exact deal link first, then by distinctive normalised-title fragment —
    never by the random id, which changes on every daily run. Returns the
    number of deals overridden."""
    overridden = 0
    for deal in deals:
        image = by_link.get(deal.get("link", ""))
        if not image:
            norm = normalize_title(deal.get("title", ""))
            for fragment, url in by_title.items():
                if fragment and fragment in norm:
                    image = url
                    break
        if image:
            deal["image"] = image
            overridden += 1
    return overridden


def update_products():
    base_dir = os.path.dirname(os.path.dirname(__file__))
    enhanced_path = os.path.join(os.path.dirname(__file__), "enhanced_deals.json")
    products_js_path = os.path.join(base_dir, "products.js")

    if not os.path.exists(enhanced_path):
        print("No enhanced deals found.")
        return

    with open(enhanced_path, "r") as f:
        new_deals = json.load(f)

    # Read existing products.js
    with open(products_js_path, "r") as f:
        content = f.read()

    # Keep hand-added affiliate entries: anything already in products.js
    # whose id is NOT in today's feed. The daily feed regenerates from
    # scratch, so without this step hand-added deals would be wiped
    # every run. Entries whose id IS in the feed are refreshed from the
    # feed, so the feed always wins for deals it still carries.
    kept = []
    try:
        aff_start = content.find("const affiliateProducts = [")
        if aff_start != -1:
            aff_end = content.find("];", aff_start) + 2
            existing = json.loads(content[aff_start + len("const affiliateProducts = "):aff_end - 1])
            feed_ids = {d.get("id") for d in new_deals}
            seen = set()
            for entry in existing:
                eid = entry.get("id")
                if eid is not None and eid not in feed_ids and eid not in seen:
                    seen.add(eid)
                    kept.append(entry)
            if kept:
                print(f"Keeping {len(kept)} hand-added deal(s) not in today's feed.")
    except Exception as e:
        print(f"Warning: could not read existing affiliate deals ({e}); writing feed deals only.")
        kept = []

    # Hand-added deals lead, then today's feed deals.
    merged_deals = kept + new_deals

    # Durable picture fix: verified image overrides
    # (automation/image_overrides.json) keyed by deal link / normalised
    # title — never the random id — applied to every merged deal after
    # enhancement, so corrected pictures survive every daily run.
    by_link, by_title = load_overrides(os.path.dirname(__file__))
    if by_link or by_title:
        n = apply_image_overrides(merged_deals, by_link, by_title)
        if n:
            print(f"Applied {n} image override(s).")

    # Let's extract digitalProducts part (manual but simple for this demo)
    digital_start = content.find("const digitalProducts = [")
    digital_end = content.find("];", digital_start) + 2
    digital_part = content[digital_start:digital_end]

    new_affiliate_js = f"const affiliateProducts = {json.dumps(merged_deals, indent=4)};"

    final_content = f"{digital_part}\n\n{new_affiliate_js}\n\nconst allProducts = [...digitalProducts, ...affiliateProducts];"

    with open(products_js_path, "w") as f:
        f.write(final_content)
    print("Successfully updated products.js with fresh deals.")

if __name__ == "__main__":
    update_products()
