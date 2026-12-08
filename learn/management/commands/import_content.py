from django.core.management.base import BaseCommand, CommandError

from learn import catalog, content, content_store, importer, puzzles


class Command(BaseCommand):
    help = "Import a content bundle (courses, puzzles, whole subjects) from a JSON file."

    def add_arguments(self, parser):
        parser.add_argument("file", help="path to the .json bundle")
        parser.add_argument("--overwrite", action="store_true", help="update courses/puzzles that already exist")
        parser.add_argument("--dry-run", action="store_true", help="check the file and show what would happen, change nothing")

    def handle(self, *args, **options):
        try:
            with open(options["file"], "rb") as handle:
                data = importer.parse(handle.read())
        except OSError as error:
            raise CommandError("Can't read the file: %s" % error)
        except importer.BundleError as error:
            raise CommandError(str(error))
        clean, errors, warnings, counts = importer.validate(
            data, {c["slug"] for c in content.COURSES}, {p["slug"] for p in puzzles.PUZZLES}, {catalog.BUILTIN_SUBJECT["slug"]})
        conflicts, plan = ([], []) if errors else content_store.check_conflicts(clean, options["overwrite"])
        errors += conflicts
        for line in warnings:
            self.stdout.write(self.style.WARNING("warning: " + line))
        if errors:
            for line in errors:
                self.stderr.write(self.style.ERROR("error: " + line))
            raise CommandError("%d problem(s) found. Nothing was imported." % len(errors))
        self.stdout.write("OK: %(subjects)d subject(s), %(courses)d course(s), %(lessons)d lesson(s), "
                          "%(questions)d question(s), %(puzzles)d puzzle(s)." % counts)
        for entry in plan:
            for course in entry["courses"]:
                self.stdout.write("  %s: %s" % (course["course"]["slug"], course["status"]))
        if options["dry_run"]:
            self.stdout.write("Dry run: nothing was saved.")
            return
        result = content_store.apply_bundle(clean, options["overwrite"])
        self.stdout.write(self.style.SUCCESS("Imported %(courses)d course(s), %(lessons)d lesson(s), %(puzzles)d puzzle(s)." % result))
