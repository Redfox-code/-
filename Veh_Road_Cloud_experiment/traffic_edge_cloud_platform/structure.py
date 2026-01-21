import os

def print_directory_tree(root_dir, prefix=""):
    """
    递归打印目录树结构
    """
    items = os.listdir(root_dir)
    items = [item for item in items if not item.startswith('.')]  # 忽略隐藏文件
    
    for i, item in enumerate(sorted(items)):
        path = os.path.join(root_dir, item)
        is_last = (i == len(items) - 1)
        
        if os.path.isdir(path):
            print(f"{prefix}{'└── ' if is_last else '├── '}{item}/")
            extension = "    " if is_last else "│   "
            print_directory_tree(path, prefix + extension)
        else:
            print(f"{prefix}{'└── ' if is_last else '├── '}{item}")

# 使用
print_directory_tree(".")