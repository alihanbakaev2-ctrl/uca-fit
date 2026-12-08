"""Exercise library, detail, favorites, and custom exercises."""

from __future__ import annotations

from django.contrib import messages
from django.contrib.auth.mixins import LoginRequiredMixin
from django.core.paginator import Paginator
from django.db import IntegrityError, transaction
from django.db.models import Exists, Max, OuterRef
from django.http import Http404, HttpRequest, HttpResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.utils.translation import gettext_lazy as _
from django.views import View
from django.views.generic import CreateView, TemplateView

from core.mixins import HtmxTemplateMixin, NavMixin
from exercises.forms import ExerciseForm
from exercises.models import (
    Exercise,
    ExerciseStatus,
    FavoriteExercise,
    Muscle,
)
from exercises.progress import (
    chart_json,
    lines,
    personal_best,
    recent_sets,
    text_items,
)
from exercises.queries import (
    apply_filters,
    apply_search,
    has_active_filters,
    library_exercises,
    muscle_group_tiles,
    selected_group,
    visible_exercises,
)
from gym.loading import equipment_filter_choices
from workouts.models import TemplateExercise, WorkoutTemplate

PAGE_SIZE = 12


def _favorite_flag(user):
    return Exists(FavoriteExercise.objects.filter(user=user, exercise=OuterRef("pk")))


def _page_url(request: HttpRequest, page_number: int) -> str:
    params = request.GET.copy()
    params["page"] = str(page_number)
    encoded = params.urlencode()
    if encoded:
        return f"{request.path}?{encoded}"
    return request.path


def _equipment_chips(request: HttpRequest) -> list[dict]:
    selected = request.GET.getlist("equipment")
    return [
        {
            "key": "equipment",
            "label": _("Equipment"),
            "choices": equipment_filter_choices(),
            "selected": selected,
        }
    ]


def _list_context(request: HttpRequest, queryset, *, filter_catalog: bool) -> dict:
    query = (request.GET.get("q") or "").strip()
    group = selected_group(request.GET) if filter_catalog else None
    show_landing = filter_catalog and group is None and not query
    if filter_catalog:
        if show_landing:
            filtered = queryset
        else:
            filtered = apply_search(apply_filters(queryset, request.GET), query)
    else:
        filtered = queryset
    annotated = filtered.annotate(is_favorite=_favorite_flag(request.user))
    paginator = Paginator(annotated, PAGE_SIZE)
    page = paginator.get_page(request.GET.get("page") or 1)
    library_tab = (
        request.GET.get("tab") if request.GET.get("tab") == "mine" else "gym"
    )
    return {
        "exercises": page.object_list,
        "page_obj": page,
        "next_url": (
            _page_url(request, page.next_page_number()) if page.has_next() else ""
        ),
        "query": request.GET.get("q", ""),
        "filter_groups": _equipment_chips(request) if group is not None else [],
        "has_filters": has_active_filters(request.GET) if filter_catalog else False,
        "library_tab": library_tab,
        "muscle_groups": (
            muscle_group_tiles(queryset) if show_landing else []
        ),
        "active_group": group,
        "show_landing": show_landing,
        "show_results": not show_landing,
    }


def _template_rows(user, exercise) -> list[dict]:
    templates = WorkoutTemplate.objects.filter(owner=user).order_by("name")
    included = set(
        TemplateExercise.objects.filter(
            template__in=templates,
            exercise=exercise,
        ).values_list("template_id", flat=True)
    )
    return [
        {"template": template, "included": template.pk in included}
        for template in templates
    ]


def _muscle_labels(codes) -> list[str]:
    labels = dict(Muscle.choices)
    if not isinstance(codes, list):
        return []
    return [labels[code] for code in codes if code in labels]


class ExerciseIndexView(LoginRequiredMixin, NavMixin, HtmxTemplateMixin, TemplateView):
    template_name = "exercises/index.html"
    htmx_template_name = "exercises/partials/index_content.html"
    nav_item = "exercises"
    filter_catalog = True
    empty_title = _("No exercises yet")
    empty_filtered_title = _("No exercises match")
    empty_body = _("Custom exercises you create will show up here too.")
    empty_filtered_body = _("Try another search or clear a filter.")

    def get_queryset(self):
        tab = self.request.GET.get("tab") or "gym"
        return library_exercises(self.request.user, "mine" if tab == "mine" else "gym")

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context.update(
            _list_context(
                self.request,
                self.get_queryset(),
                filter_catalog=self.filter_catalog,
            )
        )
        filtered = context["has_filters"] or context.get("active_group") is not None
        context["empty_title"] = (
            self.empty_filtered_title if filtered else self.empty_title
        )
        context["empty_body"] = (
            self.empty_filtered_body if filtered else self.empty_body
        )
        return context

    def get(self, request: HttpRequest, *args, **kwargs) -> HttpResponse:
        target = request.htmx.target if request.htmx else None
        if target == "exercise-more":
            template = "exercises/partials/exercise_more.html"
        elif target == "exercise-results":
            template = "exercises/partials/exercise_results.html"
        else:
            return super().get(request, *args, **kwargs)
        return render(request, template, self.get_context_data())


class FavoriteListView(ExerciseIndexView):
    template_name = "exercises/favorites.html"
    htmx_template_name = "exercises/partials/favorites_content.html"
    filter_catalog = False
    empty_title = _("No favorites yet")
    empty_body = _("Tap the heart on an exercise to keep it here.")
    empty_filtered_title = empty_title
    empty_filtered_body = empty_body

    def get_queryset(self):
        return visible_exercises(self.request.user).filter(
            favorites__user=self.request.user
        )


class ExerciseDetailView(LoginRequiredMixin, NavMixin, TemplateView):
    template_name = "exercises/detail.html"
    nav_item = "exercises"

    def get_exercise(self) -> Exercise:
        slug = self.kwargs["slug"]
        user = self.request.user
        found = visible_exercises(user).filter(slug=slug).first()
        if found is not None:
            return found
        logged = (
            Exercise.objects.filter(slug=slug, session_sets__session__user=user)
            .distinct()
            .first()
        )
        if logged is not None:
            return logged
        if user.is_superuser or getattr(user, "is_gym_manager", False):
            return get_object_or_404(Exercise, slug=slug)
        raise Http404

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        exercise = self.get_exercise()
        context["exercise"] = exercise
        context["gear"] = list(exercise.equipment.all())
        context["secondary_muscles"] = _muscle_labels(exercise.secondary_muscles)
        context["instructions"] = text_items(exercise.instructions)
        context["tips"] = text_items(exercise.tips)
        context["best"] = personal_best(self.request.user, exercise)
        context["recent_sets"] = recent_sets(self.request.user, exercise)
        context["chart_json"] = chart_json(self.request.user, exercise)
        context["template_rows"] = _template_rows(self.request.user, exercise)
        context["is_favorite"] = FavoriteExercise.objects.filter(
            user=self.request.user,
            exercise=exercise,
        ).exists()
        return context


class ExerciseCreateView(LoginRequiredMixin, NavMixin, CreateView):
    form_class = ExerciseForm
    template_name = "exercises/form.html"
    nav_item = "exercises"

    def form_valid(self, form: ExerciseForm) -> HttpResponse:
        exercise = form.save(commit=False)
        exercise.is_custom = True
        exercise.status = ExerciseStatus.PRIVATE
        exercise.created_by = self.request.user
        exercise.equipment_type = (
            form.cleaned_data.get("equipment_type") or "bodyweight"
        )
        exercise.instructions = lines(form.cleaned_data["instructions_text"])
        exercise.tips = lines(form.cleaned_data["tips_text"])
        exercise.save()
        form.apply_gear(exercise)
        messages.success(self.request, _("Exercise created."))
        return redirect("exercises:detail", slug=exercise.slug)


class SuggestExerciseView(LoginRequiredMixin, View):
    def post(self, request: HttpRequest, slug: str) -> HttpResponse:
        exercise = get_object_or_404(
            Exercise,
            slug=slug,
            created_by=request.user,
            is_custom=True,
        )
        if exercise.status == ExerciseStatus.PRIVATE:
            exercise.status = ExerciseStatus.PENDING
            exercise.save(update_fields=["status"])
            messages.success(request, _("Suggested to the gym."))
        return redirect("exercises:detail", slug=slug)


class FavoriteToggleView(LoginRequiredMixin, View):
    def post(self, request: HttpRequest, slug: str) -> HttpResponse:
        exercise = get_object_or_404(visible_exercises(request.user), slug=slug)
        favorite = FavoriteExercise.objects.filter(user=request.user, exercise=exercise)
        if favorite.exists():
            favorite.delete()
            favorited = False
        else:
            try:
                FavoriteExercise.objects.create(user=request.user, exercise=exercise)
            except IntegrityError:
                pass
            favorited = True
        if request.htmx:
            return render(
                request,
                "exercises/partials/favorite_button.html",
                {"exercise": exercise, "favorited": favorited},
            )
        return redirect("exercises:detail", slug=exercise.slug)


class AddToWorkoutView(LoginRequiredMixin, View):
    def post(self, request: HttpRequest, slug: str) -> HttpResponse:
        exercise = get_object_or_404(visible_exercises(request.user), slug=slug)
        try:
            template_id = int(request.POST.get("template", ""))
        except (TypeError, ValueError) as exc:
            raise Http404 from exc
        with transaction.atomic():
            template = get_object_or_404(
                WorkoutTemplate.objects.select_for_update(),
                pk=template_id,
                owner=request.user,
            )
            already = TemplateExercise.objects.filter(
                template=template,
                exercise=exercise,
            ).exists()
            if not already:
                last = template.template_exercises.aggregate(last=Max("position"))
                TemplateExercise.objects.create(
                    template=template,
                    exercise=exercise,
                    position=(last["last"] or 0) + 1,
                )
        if request.htmx:
            return render(
                request,
                "exercises/partials/add_to_workout.html",
                {
                    "exercise": exercise,
                    "template_rows": _template_rows(request.user, exercise),
                    "add_status": (
                        _("Already in %(name)s.")
                        if already
                        else _("Added to %(name)s.")
                    )
                    % {"name": template.name},
                },
            )
        if already:
            messages.info(request, _("Already in %(name)s.") % {"name": template.name})
        else:
            messages.success(request, _("Added to %(name)s.") % {"name": template.name})
        return redirect("exercises:detail", slug=exercise.slug)
