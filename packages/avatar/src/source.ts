// Where a model comes from. Reading the bytes is the only thing that differs
// between a file picked on this PC, the placeholder and the published site.
// Checking, parsing and releasing them is shared in model.ts.
export type ModelSource = {
  // "remote" is reserved for the published model. Nothing implements it until
  // its distribution is approved in issue #4.
  kind: "placeholder" | "local" | "remote";
  name: string;
  // Should stop early when the signal is aborted, if it can.
  read: (signal?: AbortSignal) => Promise<ArrayBuffer>;
};

export const fileSource = (file: File): ModelSource => ({
  kind: "local",
  name: file.name,
  read: () => file.arrayBuffer(),
});
