from django.urls import path

from progress import views

urlpatterns = [
    path('progress/weights', views.WeightListView.as_view()),
    path('progress/weights/<str:date>', views.WeightView.as_view()),
    path('progress/summary', views.TrainingSummaryView.as_view()),
    path('workout-logs', views.WorkoutLogListView.as_view()),
    path(
        'workout-logs/<str:date>/exercises/<str:exercise_id>',
        views.ExerciseMarkView.as_view(),
    ),
    path('workout-logs/<str:date>/finish', views.FinishSessionView.as_view()),
]
