"""Google OAuth refresh for an already authorized local installation."""
import os
import time
import threading
import json
from urllib.request import Request, build_opener
from urllib.parse import urlencode
from urllib.error import HTTPError, URLError
from providers.http_clients import APIError, NoRedirect

def exchange(fields):
    req = Request("https://oauth2.googleapis.com/token",
        data=urlencode(fields).encode(), method="POST",
        headers={"Content-Type":"application/x-www-form-urlencoded"})
    try:
        with build_opener(NoRedirect()).open(req,timeout=30) as response:
            data=response.read(65537)
            if len(data)>65536:
                raise APIError()
            return json.loads(data)
    except HTTPError as exc:
        with exc:
            status = exc.code
        raise APIError(status) from None
    except (URLError, OSError, ValueError):
        raise APIError() from None

class RefreshTokenProvider:
    def __init__(self, client_id, refresh_token, client_secret=None,
                 exchange_token=exchange, clock=time.monotonic):
        if not client_id or not refresh_token:
            raise ValueError("Google OAuth configuration missing")
        self.fields={"client_id":client_id,"refresh_token":refresh_token,
                     "grant_type":"refresh_token"}
        if client_secret:
            self.fields["client_secret"]=client_secret
        self.exchange=exchange_token
        self.clock=clock
        self.token=None
        self.deadline=0
        self.lock=threading.Lock()
    @classmethod
    def from_env(cls):
        return cls(os.getenv("GOOGLE_CLIENT_ID"),os.getenv("GOOGLE_REFRESH_TOKEN"),
                   os.getenv("GOOGLE_CLIENT_SECRET"))
    def __call__(self):
        with self.lock:
            if self.token and self.clock()<self.deadline:
                return self.token
            start=self.clock()
            result=self.exchange(dict(self.fields))
            try:
                token=result["access_token"]
                ttl=int(result["expires_in"])
                if not isinstance(token,str) or not token or ttl<=0:
                    raise ValueError()
                if result.get("token_type","Bearer").lower()!="bearer":
                    raise ValueError()
            except (KeyError,TypeError,ValueError,AttributeError):
                raise APIError() from None
            self.token=token
            self.deadline=start+max(0,ttl-60)
            return token
