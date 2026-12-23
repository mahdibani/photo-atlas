"""Semantic grouping of photos by the meaning of their descriptions."""

import math
from dataclasses import dataclass

from exceptions import EmbeddingUnavailableError


@dataclass(frozen=True)
class PhotoDescription:
    """Title and comment of one photo, as stored by the photo service."""

    photo_id: int
    title: str
    comment: str

    @property
    def text(self) -> str:
        """Text given to the embedder: title and comment together."""
        return ". ".join(part.strip() for part in (self.title, self.comment) if part.strip())


class TextEmbedder:
    """Turns texts into vectors with a small offline model (model2vec)."""

    def __init__(self, model_path: str) -> None:
        self._model_path = model_path
        self._model = None

    def _load(self):
        # Imported here so that the tests, which use a fake embedder,
        # do not need model2vec installed.
        try:
            from model2vec import StaticModel

            return StaticModel.from_pretrained(self._model_path)
        except Exception as exc:  # missing library, missing or corrupt model files
            raise EmbeddingUnavailableError(
                f"Embedding model cannot be loaded from {self._model_path}: {exc}"
            ) from exc

    def embed(self, texts: list[str]) -> list[list[float]]:
        if self._model is None:
            self._model = self._load()  # loaded once, on the first request
        return self._model.encode(texts).tolist()


def cosine(a: list[float], b: list[float]) -> float:
    """Cosine similarity: 1 = same direction (same meaning), 0 = unrelated."""
    dot = sum(x * y for x, y in zip(a, b))
    norm = math.sqrt(sum(x * x for x in a)) * math.sqrt(sum(y * y for y in b))
    return dot / norm if norm else 0.0


def group_by_meaning(vectors: list[list[float]], threshold: float) -> list[list[int]]:
    """Group vectors whose meaning is close.

    Each vector joins the existing group it is most similar to, if that
    similarity reaches the threshold; otherwise it starts a new group.
    A group is represented by the sum of its vectors: the sum points in the
    average direction, and cosine similarity only depends on direction.
    Returns the indexes of the vectors in each group.
    """
    groups: list[list[int]] = []
    sums: list[list[float]] = []
    for index, vector in enumerate(vectors):
        best_group, best_score = None, threshold
        for g, group_sum in enumerate(sums):
            score = cosine(vector, group_sum)
            if score >= best_score:
                best_group, best_score = g, score
        if best_group is None:
            groups.append([index])
            sums.append(list(vector))
        else:
            groups[best_group].append(index)
            sums[best_group] = [s + v for s, v in zip(sums[best_group], vector)]
    return groups


def build_semantic_groups(
    photographer_id: str,
    photos: list[PhotoDescription],
    embedder: TextEmbedder,
    threshold: float,
    limit: int,
    offset: int,
) -> dict:
    """Build the JSON payload of the semantic-groups resource."""
    described = [p for p in photos if p.text]
    undescribed = [p.photo_id for p in photos if not p.text]

    vectors = embedder.embed([p.text for p in described]) if described else []
    index_groups = group_by_meaning(vectors, threshold)

    groups = []
    for members in index_groups:
        group_sum = [sum(values) for values in zip(*(vectors[i] for i in members))]
        # Label: title of the photo closest to the centre of the group.
        central = max(members, key=lambda i: cosine(vectors[i], group_sum))
        groups.append(
            {
                "label": described[central].title or described[central].comment,
                "photo_count": len(members),
                "photos": [
                    {
                        "photo_id": described[i].photo_id,
                        "title": described[i].title,
                        "comment": described[i].comment,
                    }
                    for i in members
                ],
            }
        )

    # Biggest groups first; ties keep the order of the photos.
    groups.sort(key=lambda g: -g["photo_count"])

    return {
        "photographer_id": photographer_id,
        "total_photos": len(photos),
        "described_photos": len(described),
        "undescribed_photos": len(undescribed),
        "undescribed_photo_ids": undescribed,
        "total_groups": len(groups),
        "limit": limit,
        "offset": offset,
        "groups": groups[offset : offset + limit],
    }
