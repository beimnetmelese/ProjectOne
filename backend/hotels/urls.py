from django.urls import path
from .views import (
    ApproveHotelView,
    HotelServiceDetailView,
    HotelServiceListCreateView,
    ManageHotelDetailView,
    ManageHotelListCreateView,
    PublicHotelDetailView,
    PublicHotelListView,
    RoomDetailView,
    RoomListCreateView,
    RoomTypeDetailView,
    RoomTypeListCreateView,
    StaffTaskDetailView,
    StaffTaskListCreateView,
)

urlpatterns = [
    path('public/', PublicHotelListView.as_view(), name='public-hotels'),
    path('public/<slug:slug>/', PublicHotelDetailView.as_view(), name='public-hotel-detail'),
    path('manage/', ManageHotelListCreateView.as_view(), name='manage-hotels'),
    path('manage/<uuid:pk>/', ManageHotelDetailView.as_view(), name='manage-hotel-detail'),
    path('manage/<uuid:pk>/approve/', ApproveHotelView.as_view(), name='approve-hotel'),
    path('room-types/', RoomTypeListCreateView.as_view(), name='room-types'),
    path('room-types/<uuid:pk>/', RoomTypeDetailView.as_view(), name='room-type-detail'),
    path('rooms/', RoomListCreateView.as_view(), name='rooms'),
    path('rooms/<uuid:pk>/', RoomDetailView.as_view(), name='room-detail'),
    path('services/', HotelServiceListCreateView.as_view(), name='services'),
    path('services/<uuid:pk>/', HotelServiceDetailView.as_view(), name='service-detail'),
    path('tasks/', StaffTaskListCreateView.as_view(), name='staff-tasks'),
    path('tasks/<uuid:pk>/', StaffTaskDetailView.as_view(), name='staff-task-detail'),
]
