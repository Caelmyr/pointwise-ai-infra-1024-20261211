from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
from urllib.parse import parse_qs, urlsplit


ROUTES = {
    '/order': ('order', ('order',)),
    '/permit': ('permit', ('kit',)),
    '/outstanding': ('outstanding', ()),
    '/operations': ('operations', ('rack',)),
}


def respond(app, request):
    address = urlsplit(request)
    if address.path == '/healthz':
        return HTTPStatus.OK, {'up': True}
    if address.path == '/routes':
        return HTTPStatus.OK, {'reading': [*ROUTES, '/healthz', '/routes']}
    if address.path not in ROUTES:
        return HTTPStatus.NOT_FOUND, {'problem': 'unrecognized path'}
    fields = parse_qs(address.query)
    target, keys = ROUTES[address.path]
    if any(len(fields.get(name, [])) != 1 for name in keys):
        return HTTPStatus.BAD_REQUEST, {'problem': 'required parameter missing or repeated'}
    try:
        result = getattr(app, target)(**{name: fields[name][0] for name in keys})
    except ValueError as failure:
        return HTTPStatus.UNPROCESSABLE_ENTITY, {'problem': str(failure)}
    return HTTPStatus.OK, result


def serve(app, host, port):
    class Station(BaseHTTPRequestHandler):
        def do_GET(self):
            status, body = respond(app, self.path)
            payload = json.dumps(body).encode()
            self.send_response(status)
            self.send_header('Content-Length', str(len(payload)))
            self.send_header('Content-Type', 'application/json')
            self.end_headers()
            self.wfile.write(payload)

    with ThreadingHTTPServer((host, port), Station) as opened:
        opened.serve_forever()
