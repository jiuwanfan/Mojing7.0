import asyncio
import unittest

from queue_store import QueueStore


class QueueStoreTests(unittest.TestCase):
    def test_finish_can_mark_partial_failure(self):
        async def run():
            import tempfile
            from pathlib import Path

            with tempfile.TemporaryDirectory() as temp_dir:
                queue = QueueStore(Path(temp_dir) / "jobs.sqlite3")
                await queue.init()

                job_id = await queue.enqueue({"name": "check", "nodes": [], "edges": [], "variables": {}})
                claimed = await queue.claim_next()
                self.assertTrue(claimed and claimed[0] == job_id)

                await queue.finish(job_id, {"failed_nodes": ["node_1"]}, status="failed")

                job = await queue.get_job(job_id)
                self.assertIsNotNone(job)
                self.assertEqual(job["status"], "failed")
                self.assertIn("node_1", job["result"] or "")

        asyncio.run(run())

    def test_cancel_pending_job(self):
        async def run():
            import tempfile
            from pathlib import Path

            with tempfile.TemporaryDirectory() as temp_dir:
                queue = QueueStore(Path(temp_dir) / "jobs.sqlite3")
                await queue.init()

                job_id = await queue.enqueue({"name": "cancel", "nodes": [], "edges": [], "variables": {}})

                self.assertTrue(await queue.cancel(job_id))
                job = await queue.get_job(job_id)
                self.assertIsNotNone(job)
                self.assertEqual(job["status"], "cancelled")
                self.assertIsNone(await queue.claim_next())

        asyncio.run(run())


if __name__ == "__main__":
    unittest.main()
