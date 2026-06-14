from django.urls import path
from route_planner.api.views import RouteView, HealthView

urlpatterns = [
    path('route/', RouteView.as_view(), name='route'),
    path('health/', HealthView.as_view(), name='health'),
]
