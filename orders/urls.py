from django.urls import path

from . import views

urlpatterns = [
    path("", views.DashboardView.as_view(), name="dashboard"),
    path("ordenes/", views.OrderListView.as_view(), name="order_list"),
    path("ordenes/nueva/", views.OrderCreateView.as_view(), name="order_create"),
    path("ordenes/exportar.csv", views.OrderExportView.as_view(), name="order_export"),
    path("ordenes/<int:pk>/", views.OrderDetailView.as_view(), name="order_detail"),
    path("ordenes/<int:pk>/editar/", views.OrderUpdateView.as_view(), name="order_update"),
    path("ordenes/<int:pk>/estatus/", views.OrderStatusView.as_view(), name="order_status"),
]
