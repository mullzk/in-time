from django.contrib.staticfiles.storage import ManifestStaticFilesStorage


class HashedStaticFilesStorage(ManifestStaticFilesStorage):
    """Content-hashes static filenames so browsers never serve stale copies.

    Also rewrites the relative import paths inside our ES modules, so a
    change anywhere in the module graph changes the hash of every importer.
    Django's blanket ``support_js_module_import_aggregation`` flag is left
    off: its regexes false-positive on string literals inside the minified
    vendor bundles, so the rewrite patterns are applied only to our own
    module trees. Vendor bundles import nothing, so they need no rewriting.
    """

    # The private attribute is untyped in django-stubs; duplicating the
    # regexes here instead would drift on Django upgrades.
    _our_module_patterns = (
        ManifestStaticFilesStorage._js_module_import_aggregation_patterns[1]  # type: ignore[attr-defined]
    )
    # Every tree of our own modules, so an import left unhashed can never serve
    # a cached module against a freshly hashed importer. A tree missing here is
    # caught by test_every_module_tree_has_its_imports_rewritten.
    patterns = ManifestStaticFilesStorage.patterns + (
        ("viz-core/*.js", _our_module_patterns),
        ("takt/*.js", _our_module_patterns),
        ("puls/*.js", _our_module_patterns),
        ("kaskade/*.js", _our_module_patterns),
        ("zeitkarte/*.js", _our_module_patterns),
    )
