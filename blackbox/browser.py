"""Contextes Playwright confinés à la cible locale."""
from .target import Target, is_allowed_url


def new_context(browser, target: Target, store=None):
    ctx = browser.new_context(locale="fr-FR")

    def guard(route):
        url = route.request.url
        if url.startswith(("data:", "blob:", "about:")) or is_allowed_url(url, target.allowed_hosts):
            route.continue_()
        else:
            if store:
                store.log("network", f"requête externe bloquée : {url}", level="warn")
            route.abort()

    ctx.route("**/*", guard)
    return ctx


FORMS_JS = """
() => Array.from(document.forms).map(f => ({
  id: f.id || null,
  action: new URL(f.getAttribute('action') || location.href, location.href).pathname,
  method: (f.getAttribute('method') || 'get').toLowerCase(),
  fields: Array.from(f.elements).filter(e => e.name).map(e => ({
    name: e.name, tag: e.tagName.toLowerCase(), type: (e.type || '').toLowerCase(),
    required: !!e.required, min: e.getAttribute('min'), max: e.getAttribute('max'),
    minlength: e.getAttribute('minlength'), maxlength: e.getAttribute('maxlength')
  }))
}))
"""

def locate_form(page, action_template):
    """Locator du premier formulaire de la page dont l'action correspond au modèle de chemin."""
    from .model import path_template
    for i, f in enumerate(page.evaluate(FORMS_JS)):
        if path_template(f["action"]) == action_template:
            return page.locator("form").nth(i)
    raise LookupError(f"aucun formulaire d'action {action_template} sur {page.url}")


LINKS_JS = """
() => Array.from(document.querySelectorAll('a[href]')).map(a => ({href: a.href, text: a.textContent.trim()}))
"""
