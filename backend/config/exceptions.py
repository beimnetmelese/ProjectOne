"""
Secure DRF exception handler: never leaks stack traces, SQL errors, or internal paths.
Logs detailed errors internally for debugging and security monitoring.
"""
import logging
from django.core.exceptions import PermissionDenied, ValidationError as DjangoValidationError
from django.http import Http404
from rest_framework import status
from rest_framework.exceptions import APIException, Throttled
from rest_framework.response import Response
from rest_framework.views import exception_handler

logger = logging.getLogger('security.errors')


def secure_exception_handler(exc, context):
    view = context.get('view')
    request = context.get('request')
    view_name = view.__class__.__name__ if view else 'UnknownView'

    if isinstance(exc, Http404):
        return Response(
            {'error': 'The requested resource was not found.', 'code': 'not_found'},
            status=status.HTTP_404_NOT_FOUND,
        )

    if isinstance(exc, PermissionDenied):
        return Response(
            {'error': 'You do not have permission to perform this action.', 'code': 'permission_denied'},
            status=status.HTTP_403_FORBIDDEN,
        )

    if isinstance(exc, DjangoValidationError):
        return Response(
            {'error': 'Invalid input provided.', 'details': exc.messages, 'code': 'validation_error'},
            status=status.HTTP_400_BAD_REQUEST,
        )

    response = exception_handler(exc, context)

    if response is not None:
        if isinstance(exc, Throttled):
            return Response(
                {
                    'error': f'Too many requests. Please wait {int(exc.wait or 60)} seconds and try again.',
                    'code': 'rate_limited',
                },
                status=status.HTTP_429_TOO_MANY_REQUESTS,
            )
        # Normalize DRF error payloads cleanly
        data = response.data
        if isinstance(data, dict) and 'detail' in data and len(data) == 1:
            response.data = {'error': str(data['detail']), 'code': getattr(exc, 'default_code', 'error')}
        return response

    # Unhandled server exception: log internally, return generic safe message
    logger.exception(
        'Unhandled exception in %s (path=%s, user=%s)',
        view_name,
        getattr(request, 'path', ''),
        getattr(getattr(request, 'user', None), 'email', 'anonymous'),
        exc_info=exc,
    )
    return Response(
        {'error': 'An unexpected server error occurred. Please try again later.', 'code': 'internal_error'},
        status=status.HTTP_500_INTERNAL_SERVER_ERROR,
    )
