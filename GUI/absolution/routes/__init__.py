"""Route-group assembly for the Absolution WebRuntime app."""


def register_routes(app):
    from . import actions, assets, diagnostics, pages, prompts, streams, watch
    app.register_blueprint(actions.bp)
    app.register_blueprint(assets.bp)
    app.register_blueprint(diagnostics.bp)
    app.register_blueprint(prompts.bp)
    app.register_blueprint(streams.bp)
    app.register_blueprint(watch.bp)
    app.register_blueprint(pages.bp)
