"""One conversion per process. Keep native-library output off the JSON stream."""
import os
import sys
import traceback


def main():
    with os.fdopen(os.dup(1),"wb") as stream:
        os.dup2(2,1)
        from .inputs import MAX_BYTES, decode, convert
        from .pipeline import encode
        def send(**values):
            stream.write(encode(values)+b"\n")
            stream.flush()
        try:
            im=decode(sys.stdin.buffer.read(MAX_BYTES+1))
        except ValueError as e:
            send(error=str(e))
            return
        try:
            obj,metrics=convert(im,sys.argv[1],sys.argv[2],lambda tag:send(step=tag))
            send(project=obj,stats=metrics)
        except Exception:
            traceback.print_exc()
            send(error="无法完成分层。请尝试快速提线、精简填色或裁剪图片。")


if __name__=="__main__":
    main()
