# Runs INSIDE molab kernel via marimo pair execute --file.
# Downloads v2 dataset+script from Google Drive (folder molab-lora-qa synced
# from local G:/My Drive), then launches Spark->Ornith training sequentially
# detached (logs /marimo/train_v2_<model>.log) so pair-call timeouts don't
# kill it. Poll by reading the log tails via a short pair execute.
import os, subprocess, sys

os.chdir("/marimo")
from gdrive_fsspec import GoogleDriveFileSystem
fs = GoogleDriveFileSystem(use_listings_cache=False, skip_instance_cache=True,
                           auth_kwargs={"use_local_webserver": False})
for name in ("finetune_data_qa_v2.jsonl", "molab_lora_generic_v2.py"):
    fs.get(f"molab-lora-qa/{name}", f"/marimo/{name}")
    print("downloaded", name, os.path.getsize(f"/marimo/{name}"), flush=True)

cmd = ("{py} /marimo/molab_lora_generic_v2.py --base XHToken/Spark-X2.6-1.7B "
       "--data /marimo/finetune_data_qa_v2.jsonl --steps 3000 --out ./lora_out_spark_v2 "
       "> /marimo/train_v2_spark.log 2>&1; "
       "{py} /marimo/molab_lora_generic_v2.py --base ornith-ai/Ornith-1.5-9B "
       "--data /marimo/finetune_data_qa_v2.jsonl --steps 3000 --out ./lora_out_ornith_v2 "
       "> /marimo/train_v2_ornith.log 2>&1; "
       "echo ALLDONE > /marimo/train_v2_done.txt").format(py=sys.executable)
p = subprocess.Popen(["bash", "-c", cmd], cwd="/marimo")
print("launched chain pid", p.pid, flush=True)
