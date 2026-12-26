import os

# LiteLLM downloads its price list from GitHub on import unless this is set.
# Using the list bundled with the pinned version keeps logged costs reproducible.
os.environ.setdefault("LITELLM_LOCAL_MODEL_COST_MAP", "True")

# Presidio checks email domains with tldextract, which also downloads a list on first use.
# An empty URL list makes it use the copy bundled with the package.
os.environ.setdefault("TLDEXTRACT_PUBLIC_SUFFIX_LIST_URLS", "")
