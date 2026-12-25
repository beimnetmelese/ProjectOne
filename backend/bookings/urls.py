from django.urls import path
from .views import (
    CancelCustomerReservationView,
    CustomerReservationListCreateView,
    HotelPaymentListView,
    HotelReservationListView,
    MarkNotificationReadView,
    NotificationListView,
    OperationalAnalyticsView,
    TransitionReservationStatusView,
)

urlpatterns = [
    path('reservations/', CustomerReservationListCreateView.as_view(), name='customer-reservations'),
    path('reservations/<uuid:pk>/cancel/', CancelCustomerReservationView.as_view(), name='cancel-reservation'),
    path('hotel-reservations/', HotelReservationListView.as_view(), name='hotel-reservations'),
    path('reservations/<uuid:pk>/transition/', TransitionReservationStatusView.as_view(), name='transition-reservation'),
    path('payments/', HotelPaymentListView.as_view(), name='hotel-payments'),
    path('analytics/', OperationalAnalyticsView.as_view(), name='analytics'),
    path('notifications/', NotificationListView.as_view(), name='notifications'),
    path('notifications/<uuid:pk>/read/', MarkNotificationReadView.as_view(), name='notification-read'),
]
