from django.urls import path

from plans import views

urlpatterns = [
    path('routine', views.RoutineView.as_view()),
    path('routine/generate', views.RoutineGenerateView.as_view()),
    path(
        'routine/exercises/<str:exercise_id>/alternative',
        views.ExerciseAlternativeView.as_view(),
    ),
    path(
        'routine/exercises/<str:exercise_id>/alternative/<str:proposal_id>/accept',
        views.ExerciseAlternativeAcceptView.as_view(),
    ),
    path('diet', views.DietView.as_view()),
    path('diet/generate', views.DietGenerateView.as_view()),
    path('diet/meals/<str:meal_id>/alternative', views.RecipeAlternativeView.as_view()),
    path(
        'diet/meals/<str:meal_id>/alternative/<str:proposal_id>/accept',
        views.RecipeAlternativeAcceptView.as_view(),
    ),
]
