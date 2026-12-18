export async function requestRoadmap(profile, signal) {
  const response = await fetch(new URL("./api/roadmap", import.meta.url), {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(profile),
    signal,
  });
  const result = await response.json();
  if (!response.ok) throw new Error(result.error_uk || "Не вдалося завантажити навчальний план.");
  return result;
}
