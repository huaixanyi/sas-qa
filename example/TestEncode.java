import com.nankang.cati.nutil.utility.MsXmlConvert;

public class TestEncode {
    public static void main(String[] args) throws Exception {
        String[] samples = {
            "【单选】S0.记录",
            " IF  #Q58-C#=5  THEN  #Q73-12-D#=TRUE ",
            "Q1. 您的满意度是？(可多选)",
            "normal_text_123",
            "1_start_with_digit",
            "_x0020_already_encoded",
            "a:b:c"
        };
        for (String s : samples) {
            String encoded = MsXmlConvert.encodeLocalName(s);
            String decoded = MsXmlConvert.decodeName(encoded);
            System.out.println("RAW:     " + s);
            System.out.println("ENCODED: " + encoded);
            System.out.println("DECODED: " + decoded);
            System.out.println("MATCH:   " + s.equals(decoded));
            System.out.println();
        }
    }
}
