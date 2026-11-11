# -*- coding: utf-8 -*-
import subprocess
import json
import os
import sys

from msxml_convert import encode_local_name, decode_name

# Test cases
test_cases = [
    "【单选】S0.记录",
    " IF  #Q58-C#=5  THEN  #Q73-12-D#=TRUE ",
    "Q1. 您的满意度是？(可多选)",
    "normal_text_123",
    "1_start_with_digit",
    "_x0020_already_encoded",
    "a:b:c",
    "COUNT(#Q1-I-S#) > 0",
    "SUM(#Q1.1-J-S#) = 100",
    "SET #Q1-C# = 1",
    "GOTO Q2",
    "【矩阵单选题】",
    "Hello World!",
    "123",
    "test_abc-def.xyz",
    "~`!@#$%^&*()_+-=[]{}|;':\",./<>?",
    "特殊字符：\t \n \r",
    "_x1234_test",
    "_X1234_uppercase",
    "_x12345678_long",
    "A",
    "",
    "多行文本\n第一行\r\n第二行"
]

# Write test cases to a temporary file for Java to read
with open("test_inputs.json", "w", encoding="utf-8") as f:
    json.dump(test_cases, f, ensure_ascii=False)

# Java tester program
java_code = """
import com.nankang.cati.nutil.utility.MsXmlConvert;
import java.io.File;
import java.nio.charset.StandardCharsets;
import java.nio.file.Files;
import java.util.ArrayList;
import java.util.List;

public class JavaParityCheck {
    public static void main(String[] args) throws Exception {
        byte[] bytes = Files.readAllBytes(new File("test_inputs.json").toPath());
        String content = new String(bytes, StandardCharsets.UTF_8);
        
        // Parse simple JSON string array
        List<String> list = new ArrayList<>();
        int i = 0;
        while (i < content.length()) {
            int start = content.indexOf('\"', i);
            if (start == -1) break;
            int end = start + 1;
            StringBuilder sb = new StringBuilder();
            while (end < content.length()) {
                char c = content.charAt(end);
                if (c == '\\\\') {
                    char next = content.charAt(end + 1);
                    if (next == '\"') sb.append('\"');
                    else if (next == '\\\\') sb.append('\\\\');
                    else if (next == 'n') sb.append('\\n');
                    else if (next == 'r') sb.append('\\r');
                    else if (next == 't') sb.append('\\t');
                    else if (next == 'u') {
                        String hex = content.substring(end + 2, end + 6);
                        sb.append((char) Integer.parseInt(hex, 16));
                        end += 4;
                    }
                    end += 2;
                } else if (c == '\"') {
                    break;
                } else {
                    sb.append(c);
                    end++;
                }
            }
            list.add(sb.toString());
            i = end + 1;
        }

        java.util.Base64.Encoder b64 = java.util.Base64.getEncoder();
        for (String s : list) {
            String enc = MsXmlConvert.encodeLocalName(s);
            String dec = MsXmlConvert.decodeName(enc);
            System.out.println("B64_INPUT:" + b64.encodeToString(s.getBytes(StandardCharsets.UTF_8)));
            System.out.println("B64_ENC:" + b64.encodeToString(enc.getBytes(StandardCharsets.UTF_8)));
            System.out.println("B64_DEC:" + b64.encodeToString(dec.getBytes(StandardCharsets.UTF_8)));
            System.out.println("---RECORD_SPLIT---");
        }
    }
}
"""

with open("JavaParityCheck.java", "w", encoding="utf-8") as f:
    f.write(java_code)

# Compile Java code
res = subprocess.run(
    ["javac", "-encoding", "utf-8", "-cp", ".;需要参考的JAVA导出sur2的代码 - 副本/src/main/java/WEB-INF/lib/*", "JavaParityCheck.java"],
    capture_output=True, text=True, cwd="."
)
if res.returncode != 0:
    print("Java compilation failed:", res.stderr)
    sys.exit(1)

# Run Java code
res = subprocess.run(
    ["java", "-Dfile.encoding=UTF-8", "-cp", ".;需要参考的JAVA导出sur2的代码 - 副本/src/main/java/WEB-INF/lib/*", "JavaParityCheck"],
    capture_output=True, text=True, cwd="."
)
if res.returncode != 0:
    print("Java run failed:", res.stderr)
    sys.exit(1)

import base64

# Parse Java output
blocks = res.stdout.strip().split("---RECORD_SPLIT---")
all_matched = True

for block in blocks:
    lines = [l.strip() for l in block.strip().splitlines() if l.strip()]
    if len(lines) < 3:
        continue
    inp = base64.b64decode(lines[0].replace("B64_INPUT:", "", 1)).decode("utf-8")
    java_enc = base64.b64decode(lines[1].replace("B64_ENC:", "", 1)).decode("utf-8")
    java_dec = base64.b64decode(lines[2].replace("B64_DEC:", "", 1)).decode("utf-8")

    py_enc = encode_local_name(inp)
    py_dec = decode_name(py_enc)

    match_enc = (py_enc == java_enc)
    match_dec = (py_dec == inp)

    if not match_enc:
        print(f"[FAIL ENCODE] Raw: {inp!r}")
        print(f"  Java: {java_enc}")
        print(f"  Py:   {py_enc}")
        all_matched = False
    elif not match_dec:
        print(f"[FAIL DECODE] Raw: {inp!r}")
        print(f"  Py Dec: {py_dec!r}")
        all_matched = False
    else:
        print(f"[PASS] {inp[:30]!r} -> {py_enc[:40]}")

if all_matched:
    print("\n>>> ALL 100% MATCHED BETWEEN PYTHON AND JAVA MsXmlConvert! <<<")
else:
    print("\n>>> Some tests FAILED! <<<")

