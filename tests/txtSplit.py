import os
import re


def split_novel_chapters(input_file, output_dir='output_parts', chapters_per_file=10):
    # 确保输出目录存在
    if not os.path.exists(output_dir):
        os.makedirs(output_dir)

    # 尝试用UTF-8读取，失败则尝试GBK编码
    try:
        with open(input_file, 'r', encoding='utf-8') as f:
            content = f.read()
    except UnicodeDecodeError:
        with open(input_file, 'r', encoding='gbk', errors='ignore') as f:
            content = f.read()

    # 匹配章节标题的正则表达式
    # 支持：第1章、第一章、第1234章、第1章 标题 等
    chapter_pattern = re.compile(r'^第\s*[0-9一二三四五六七八九十百千两零]+\s*章.*', re.MULTILINE)

    # 找到所有章节的起始位置
    matches = list(chapter_pattern.finditer(content))

    if not matches:
        print("未检测到章节，请检查小说格式或正则表达式。")
        return

    chapters = []
    # 根据匹配位置截取每一章的内容
    for i in range(len(matches)):
        start = matches[i].start()
        # 如果是最后一章，结尾就是文件末尾；否则是下一章的开头
        end = matches[i + 1].start() if i + 1 < len(matches) else len(content)
        chapter_text = content[start:end].strip()
        chapters.append(chapter_text)

    print(f"共检测到 {len(chapters)} 章")

    # 按每 chapters_per_file 章拆分并写入新文件
    file_count = 0
    for i in range(0, len(chapters), chapters_per_file):
        file_count += 1
        chunk = chapters[i:i + chapters_per_file]

        # 格式化文件名，例如 part_01.txt
        output_filename = os.path.join(output_dir, f'part_{file_count:02d}.txt')

        with open(output_filename, 'w', encoding='utf-8') as f:
            for chapter in chunk:
                f.write(chapter + "\n\n")

        start_chapter = i + 1
        end_chapter = i + len(chunk)
        print(f"已生成: {output_filename} (包含第 {start_chapter} - {end_chapter} 章)")


if __name__ == "__main__":
    # 在这里修改你的源文件名称
    INPUT_FILENAME = 'novel.txt'
    # 每个文件包含的章节数
    CHAPTERS_PER_FILE = 10

    if not os.path.exists(INPUT_FILENAME):
        print(f"错误：找不到文件 {INPUT_FILENAME}，请确认文件名和路径是否正确。")
    else:
        print("开始拆分文件...")
        split_novel_chapters(INPUT_FILENAME, chapters_per_file=CHAPTERS_PER_FILE)
        print("拆分完成！所有文件已保存到 'output_parts' 文件夹中。")
