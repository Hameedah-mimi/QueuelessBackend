from django.urls import path
from . import views

urlpatterns = [
    path("firebase/", views.FirebaseSessionView.as_view(), name="auth-firebase-session"),
    path("me/", views.MeView.as_view(), name="auth-me"),
    path("me/delete-account/", views.DeleteAccountView.as_view(), name="auth-delete-account"),
    path("users/search/", views.UserSearchView.as_view(), name="user-search"),
    path("users/", views.UserListView.as_view(), name="user-list"),
    path("users/<str:pk>/", views.UserDetailView.as_view(), name="user-detail"),
]