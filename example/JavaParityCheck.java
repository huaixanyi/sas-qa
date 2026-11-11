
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
            int start = content.indexOf('"', i);
            if (start == -1) break;
            int end = start + 1;
            StringBuilder sb = new StringBuilder();
            while (end < content.length()) {
                char c = content.charAt(end);
                if (c == '\\') {
                    char next = content.charAt(end + 1);
                    if (next == '"') sb.append('"');
                    else if (next == '\\') sb.append('\\');
                    else if (next == 'n') sb.append('\n');
                    else if (next == 'r') sb.append('\r');
                    else if (next == 't') sb.append('\t');
                    else if (next == 'u') {
                        String hex = content.substring(end + 2, end + 6);
                        sb.append((char) Integer.parseInt(hex, 16));
                        end += 4;
                    }
                    end += 2;
                } else if (c == '"') {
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
