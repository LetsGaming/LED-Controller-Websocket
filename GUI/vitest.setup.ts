// jsdom has no adoptedStyleSheets, and Ionic reads it on import.
document.adoptedStyleSheets ??= []
ShadowRoot.prototype.adoptedStyleSheets ??= []

// jsdom has no canvas and logs an error for each call.
HTMLCanvasElement.prototype.getContext = () => null
