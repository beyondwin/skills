export async function api(path: string) { return fetch(`/api${path}`).then(r => r.json()); }
