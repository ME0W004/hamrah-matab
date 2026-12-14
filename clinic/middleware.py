from django.conf import settings
from django.views.debug import SafeExceptionReporterFilter


class PrivateRequestFilter(SafeExceptionReporterFilter):
    def is_active(self, request):
        return True

    def get_post_parameters(self, request):
        return {}


class PatientSessionMiddleware:
    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        response = self.get_response(request)
        if request.user.is_authenticated and response.status_code < 500:
            request.session.set_expiry(settings.SESSION_IDLE_SECONDS)
        return response
