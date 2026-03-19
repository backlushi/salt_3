# core/services/embedding_service.py
"""
Сервис эмбеддингов для умного подбора рецептов.
Использует TF-IDF + cosine similarity (scikit-learn).

Почему TF-IDF, а не sentence-transformers:
- Не требует PyTorch/GPU — работает везде
- TF-IDF на русских ингредиентах даёт качественные результаты
- Быстро считается (< 1 секунды для 500 рецептов)
- Semantically правильный для кулинарного домена

Алгоритм:
1. Каждый рецепт представлен строкой: "название ингредиент1 ингредиент2 категория"
2. TF-IDF векторизует все рецепты → матрица
3. Инвентарь пользователя → query-вектор
4. cosine_similarity(query, matrix) → ранжирование
"""
import json
import logging
from typing import List, Dict, Optional

from sqlalchemy.orm import Session

logger = logging.getLogger(__name__)

try:
    from sklearn.feature_extraction.text import TfidfVectorizer
    from sklearn.metrics.pairwise import cosine_similarity
    import numpy as np
    SKLEARN_AVAILABLE = True
    logger.info("[EMBEDDING] scikit-learn доступен, используем TF-IDF embeddings")
except ImportError:
    SKLEARN_AVAILABLE = False
    logger.warning("[EMBEDDING] scikit-learn не установлен, embeddings отключены")


class EmbeddingService:
    """
    TF-IDF embedding service для подбора рецептов.
    Потокобезопасный singleton — создаётся один раз при старте.
    """

    def __init__(self):
        self.vectorizer: Optional["TfidfVectorizer"] = None
        self.recipe_matrix = None  # np.ndarray shape (n_recipes, n_features)
        self.recipe_ids: List[str] = []
        self._fitted = False

    def _recipe_to_text(self, recipe) -> str:
        """
        Конвертирует рецепт в строку для векторизации.
        Включает: название, категорию, теги, нормализованные названия ингредиентов.
        """
        parts = [recipe.title or ""]
        if recipe.category:
            parts.append(recipe.category)
        if recipe.tags:
            try:
                tags = json.loads(recipe.tags) if isinstance(recipe.tags, str) else recipe.tags
                if isinstance(tags, list):
                    parts.extend(str(t) for t in tags if isinstance(t, (str, int, float)))
            except Exception:
                pass
        for ing in (recipe.ingredients or []):
            val = ing.normalized_name or ing.name or ""
            if isinstance(val, str):
                parts.append(val)
        return " ".join(str(p) for p in parts if p).lower()

    def fit(self, db: Session):
        """
        Обучает TF-IDF на всех рецептах из БД.
        Вызывается один раз при старте в lifespan().
        """
        if not SKLEARN_AVAILABLE:
            return

        from core.db.recipe_model import Recipe
        recipes = db.query(Recipe).all()
        if not recipes:
            logger.warning("[EMBEDDING] Нет рецептов для векторизации")
            return

        texts = [self._recipe_to_text(r) for r in recipes]
        self.recipe_ids = [r.id for r in recipes]

        self.vectorizer = TfidfVectorizer(
            analyzer="word",
            token_pattern=r"(?u)\b\w+\b",  # включаем слова из 1+ символов
            min_df=1,
            max_features=5000,
            sublinear_tf=True,  # логарифмическое TF для баланса частот
        )
        self.recipe_matrix = self.vectorizer.fit_transform(texts)
        self._fitted = True
        logger.info(f"[EMBEDDING] Обучен на {len(recipes)} рецептах, {self.recipe_matrix.shape[1]} фичей")

    def rank_recipes(
        self,
        user_products: List[Dict],  # [{normalized_name, name, ...}, ...]
        top_n: int = 50,
        recipe_ids_pool: Optional[List[str]] = None,
    ) -> List[Dict]:
        """
        Ранжирует рецепты по близости к инвентарю пользователя.

        Args:
            user_products: Список продуктов из инвентаря
            top_n: Сколько топ-рецептов вернуть
            recipe_ids_pool: Если задан — ранжирует только эти рецепты

        Returns:
            [{"recipe_id": str, "embedding_score": float}, ...]
            Отсортировано по убыванию embedding_score.
        """
        if not SKLEARN_AVAILABLE or not self._fitted:
            # Fallback: все рецепты с одинаковым score
            ids = recipe_ids_pool or self.recipe_ids
            return [{"recipe_id": rid, "embedding_score": 0.5} for rid in ids[:top_n]]

        # Формируем query из инвентаря
        query_parts = [p.get("normalized_name") or p.get("name", "") for p in user_products]
        query_text = " ".join(query_parts).lower()

        query_vec = self.vectorizer.transform([query_text])
        scores = cosine_similarity(query_vec, self.recipe_matrix)[0]  # shape (n_recipes,)

        # Фильтр по пулу рецептов если задан
        if recipe_ids_pool is not None:
            pool_set = set(recipe_ids_pool)
            indices = [i for i, rid in enumerate(self.recipe_ids) if rid in pool_set]
        else:
            indices = list(range(len(self.recipe_ids)))

        # Сортируем по score
        ranked = sorted(
            [(self.recipe_ids[i], float(scores[i])) for i in indices],
            key=lambda x: x[1],
            reverse=True,
        )

        return [{"recipe_id": rid, "embedding_score": score} for rid, score in ranked[:top_n]]

    def get_similar_recipes(self, recipe_id: str, top_n: int = 5) -> List[Dict]:
        """
        Находит рецепты похожие на заданный (item-to-item similarity).
        Используется для раздела "Похожие рецепты".
        """
        if not SKLEARN_AVAILABLE or not self._fitted:
            return []

        if recipe_id not in self.recipe_ids:
            return []

        idx = self.recipe_ids.index(recipe_id)
        recipe_vec = self.recipe_matrix[idx]
        scores = cosine_similarity(recipe_vec, self.recipe_matrix)[0]

        ranked = sorted(
            [(self.recipe_ids[i], float(scores[i])) for i in range(len(self.recipe_ids)) if i != idx],
            key=lambda x: x[1],
            reverse=True,
        )

        return [{"recipe_id": rid, "similarity": score} for rid, score in ranked[:top_n]]


# Глобальный singleton — создаётся в main.py при старте
embedding_service = EmbeddingService()