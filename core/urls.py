from django.urls import path

from . import views

urlpatterns = [
    path("auth/login", views.LoginView.as_view()),
    path("items", views.ItemListCreateView.as_view()),
    path("items/<int:item_id>", views.ItemDetailView.as_view()),
    path("items/<int:item_id>/claims", views.ItemClaimListCreateView.as_view()),
    path("items/<int:item_id>/orders", views.ItemOrderCreateView.as_view()),
    path("items/<int:item_id>/recover", views.ItemRecoverView.as_view()),
    path("claims/<int:claim_id>/approve", views.ClaimApproveView.as_view()),
    path("claims/<int:claim_id>/reject", views.ClaimRejectView.as_view()),
    path("orders/<int:order_id>/cancel", views.OrderCancelView.as_view()),
    path("orders/<int:order_id>/complete", views.OrderCompleteView.as_view()),
    path("reports", views.ReportCreateView.as_view()),
    path("me/reports", views.MyReportsView.as_view()),
    path("me/orders", views.MyOrdersView.as_view()),
    path("uploads", views.UploadView.as_view()),
    path("admin/review/queue", views.AdminQueueView.as_view()),
    path("admin/items/<int:item_id>/takedown", views.AdminTakedownView.as_view()),
    path("admin/reports/<int:report_id>/resolve", views.AdminResolveView.as_view()),
    path("admin/metrics", views.MetricsView.as_view()),
]
