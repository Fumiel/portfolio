// Keeps the model picked on a development page in this browser, so that a
// reload starts with it. Development only: never import this from src/.
const NAME = "portfolio-dev-model";

async function run<T>(
  mode: IDBTransactionMode,
  action: (store: IDBObjectStore) => IDBRequest<T>,
) {
  const db = await new Promise<IDBDatabase>((resolve, reject) => {
    const open = indexedDB.open(NAME, 1);
    open.onupgradeneeded = () => open.result.createObjectStore("files");
    open.onsuccess = () => resolve(open.result);
    open.onerror = () => reject(open.error);
  });
  try {
    return await new Promise<T>((resolve, reject) => {
      const transaction = db.transaction("files", mode);
      const request = action(transaction.objectStore("files"));
      transaction.oncomplete = () => resolve(request.result);
      transaction.onabort = () => reject(transaction.error);
    });
  } finally {
    db.close();
  }
}

export const storedModel = () =>
  run<File | undefined>("readonly", (files) => files.get("model"));
export const storeModel = (file: File) =>
  run("readwrite", (files) => files.put(file, "model"));
export const forgetModel = () =>
  run("readwrite", (files) => files.delete("model"));
