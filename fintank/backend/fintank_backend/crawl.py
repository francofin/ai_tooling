"""How search engines treat the API host.

Nothing Django serves belongs in search results: the public pages live on the
Next.js site. But Google renders those pages with JavaScript, and some sections
(the screeners, for one) load their data from /api/ in the browser, so /api/
must stay crawlable. Hence: robots.txt allows /api/ and blocks the rest (admin,
allauth, the old HTML pages), and every response carries X-Robots-Tag: noindex
so an API URL is never listed even when it is fetched.
"""
from django.http import HttpResponse

ROBOTS_TXT = "User-agent: *\nAllow: /api/\nDisallow: /\n"


def robots_txt(request):
    response = HttpResponse(ROBOTS_TXT, content_type="text/plain; charset=utf-8")
    response["Cache-Control"] = "public, max-age=86400"
    return response


class NoIndexMiddleware:
    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        response = self.get_response(request)
        response.setdefault("X-Robots-Tag", "noindex")
        return response
