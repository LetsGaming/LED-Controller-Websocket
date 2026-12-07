// jsdom has no adoptedStyleSheets, and Ionic reads it on import.
document.adoptedStyleSheets ??= []
ShadowRoot.prototype.adoptedStyleSheets ??= []
