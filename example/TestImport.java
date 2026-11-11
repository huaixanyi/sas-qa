import com.nankang.cati.nservice.provider.sur2.survey.CatiSurveyXMLReader2;
import com.nankang.cati.nmodel.parameter.sur2.QuestionnaireCopyPara;
import java.io.FileInputStream;

public class TestImport {
    public static void main(String[] args) {
        try {
            String path = args.length > 0 ? args[0] : "output_demo.sur2";
            if (!new java.io.File(path).exists() && new java.io.File("example/" + path).exists()) {
                path = "example/" + path;
            }
            System.out.println("Testing import of " + path + " with CatiSurveyXMLReader2...");
            CatiSurveyXMLReader2 reader = new CatiSurveyXMLReader2();
            FileInputStream fis = new FileInputStream(path);
            QuestionnaireCopyPara para = reader.loadNewCatiSurveyFromXmlStream(fis, 1L, 0);
            System.out.println("SUCCESS! Successfully parsed QuestionnaireCopyPara:");
            if (para.getInsertQuestionnaire2VO() != null) {
                System.out.println("  Title: " + para.getInsertQuestionnaire2VO().getTitle());
            }
            if (para.getInsertQuestion2VOs() != null) {
                System.out.println("  Questions count: " + para.getInsertQuestion2VOs().size());
            }
            if (para.getInsertItemVOs() != null) {
                System.out.println("  Items count: " + para.getInsertItemVOs().size());
            }
        } catch (Throwable t) {
            System.out.println("FAILED with exception:");
            t.printStackTrace(System.out);
        }
    }
}
